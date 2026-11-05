import os
import pandas as pd
import logging
import sys
import math
import numpy as np


sys.setrecursionlimit(10**6)

class Partitioner:
    """Create source-aware parquet partitions from OJS and OpenAlex datasets.

    The workflow loads two parquet files, harmonizes metadata used for partitioning,
    and writes `partition_<n>.parquet` files with up to 1,000,000 rows each.
    """

    PARTITION_SIZE = 1_000_000
    BALANCED_PARTITIONS = 8

    def __init__(self, input_ojs_file1,input_ojs_file2,input_openalex_file, output_file):
        """Initialize paths, runtime state, and logging.

        Args:
            input_ojs_file: Path to the OJS parquet input.
            input_openalex_file: Path to the OpenAlex parquet input.
            output_file: Output directory where partition files are written.
        """
        self.input_ojs_file1 = input_ojs_file1
        self.input_ojs_file2 = input_ojs_file2
        self.input_openalex_file = input_openalex_file
        self.output_file = output_file
        self.log_folder = output_file
        self.text_df = None
        self.saved_partitions = 0

        os.makedirs(self.log_folder, exist_ok=True)

        # Initialize logger
        self.logger = logging.getLogger(f"{__name__}.{id(self)}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.logger.handlers.clear()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        # Log to console
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        ch.setFormatter(formatter)
        self.logger.addHandler(ch)

        # Log to file
        log_file = os.path.join(self.log_folder, 'partitions.log')
        fh = logging.FileHandler(log_file)  # File handler for logging to file
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)  # Add file handler to logger

    @staticmethod
    def _prefix_pub_ids(df, source_prefix):
        """Prefix `Pub_ID` values with a source label when needed.

        Existing identifiers that already start with the prefix are preserved.

        Args:
            df: Input dataframe expected to include a `Pub_ID` column.
            source_prefix: Prefix to prepend (for example, `ojs-` or `oa-`).

        Returns:
            The same dataframe with updated `Pub_ID` values.
        """
        # Keep source-specific identifiers distinct in merged outputs.
        pub_ids = df['Pub_ID'].astype(str)
        already_prefixed = pub_ids.str.startswith(source_prefix)
        df['Pub_ID'] = np.where(already_prefixed, pub_ids, source_prefix + pub_ids)
        return df

    @staticmethod
    def _allocate_counts(total, proportions, capacities):
        """Allocate integer counts from proportions while respecting capacities.

        This method first assigns floor-based counts from proportional targets,
        then distributes leftover rows to keys with the highest fractional
        remainders while still having available capacity.

        Args:
            total: Total number of rows to allocate.
            proportions: Mapping of key -> target proportion.
            capacities: Mapping of key -> max available rows.

        Returns:
            Dict mapping each key to an integer allocation.
        """
        keys = list(proportions.keys())
        if total <= 0 or not keys:
            return {k: 0 for k in keys}

        counts = {}
        remainders = {}
        for key in keys:
            raw = total * float(proportions.get(key, 0.0))
            base = int(math.floor(raw))
            cap = int(capacities.get(key, 0))
            assigned = min(base, cap)
            counts[key] = assigned
            remainders[key] = raw - math.floor(raw)

        current = sum(counts.values())
        if current < total:
            while current < total:
                candidates = [
                    key for key in keys
                    if counts[key] < int(capacities.get(key, 0))
                ]
                if not candidates:
                    break

                key = max(
                    candidates,
                    key=lambda x: (
                        remainders.get(x, 0.0),
                        capacities.get(x, 0) - counts[x]
                    )
                )
                counts[key] += 1
                current += 1

        return counts

    @staticmethod
    def _normalize_domain(series):
        """Normalize domain labels into a consistent string representation.

        Missing or empty values are converted to `UNKNOWN`.

        Args:
            series: Pandas Series containing domain labels.

        Returns:
            Normalized pandas Series.
        """
        return series.fillna("UNKNOWN").astype(str).str.strip().replace("", "UNKNOWN")

    @staticmethod
    def _normalize_pub_id_for_join(series):
        """Normalize publication IDs to a comparable string key.

        This removes known source prefixes and trailing decimal artifacts
        (for example, `123.0` -> `123`) so mixed numeric/string identifiers
        can be joined safely.

        Args:
            series: Pandas Series containing publication IDs.

        Returns:
            Pandas Series with normalized string IDs.
        """
        normalized = series.astype("string").str.strip()
        normalized = normalized.str.replace(r"^(ojs-|oa-)", "", regex=True)
        normalized = normalized.str.replace(r"\.0+$", "", regex=True)
        return normalized

    def read_data(self):
        """Load OJS and OpenAlex parquet files and prepare a combined dataframe.

        Steps:
        1. Read both parquet inputs.
        2. Prefix publication IDs to keep source identifiers distinct.
        3. Build normalized `__domain` and `__source` helper columns.
        4. Concatenate and shuffle rows for robust partition sampling.

        Raises:
            Exception: Re-raises any read or transformation errors after logging.
        """
        self.logger.info("Reading input parquet files")
        try:
            ojs_df = pd.read_parquet(self.input_ojs_file1)
            ojs_df_discipline = pd.read_parquet(self.input_ojs_file2)

            ojs_df["__join_pub_id"] = self._normalize_pub_id_for_join(ojs_df["Pub_ID"])
            ojs_df_discipline["__join_pub_id"] = self._normalize_pub_id_for_join(ojs_df_discipline["id"])
            ojs_df = ojs_df.merge(
                ojs_df_discipline[["__join_pub_id", "domainid"]],
                on="__join_pub_id",
                how="left",
            )
            ojs_df = ojs_df.drop(columns=["__join_pub_id"])
            ojs_df = self._prefix_pub_ids(ojs_df, 'ojs-')

            openalex_df = pd.read_parquet(self.input_openalex_file)
            openalex_df = self._prefix_pub_ids(openalex_df, 'oa-')

            ojs_domain_col = "domainid" if "domainid" in ojs_df.columns else None
            openalex_domain_col = "domainid" if "domainid" in openalex_df.columns else None

            if ojs_domain_col is None:
                self.logger.warning("No domain column found in OJS input. Using UNKNOWN for all OJS rows.")
                ojs_df["__domain"] = "UNKNOWN"
            else:
                ojs_df["__domain"] = self._normalize_domain(ojs_df[ojs_domain_col])

            if openalex_domain_col is None:
                self.logger.warning("No domain column found in OpenAlex input. Using UNKNOWN for all OpenAlex rows.")
                openalex_df["__domain"] = "UNKNOWN"
            else:
                openalex_df["__domain"] = self._normalize_domain(openalex_df[openalex_domain_col])

            ojs_df["__source"] = "ojs"
            openalex_df["__source"] = "openalex"

            self.text_df = pd.concat([ojs_df, openalex_df], ignore_index=True)
            self.text_df = self.text_df.sample(frac=1.0, random_state=42).reset_index(drop=True)

            self.logger.info(f"Loaded OJS records: {len(ojs_df):,}")
            self.logger.info(f"Loaded OpenAlex records: {len(openalex_df):,}")
            self.logger.info(f"Total combined records: {len(self.text_df):,}")
        except Exception as e:
            self.logger.error(f"Failed to read data: {e}")
            raise

    def _save_partition(self, partition_df, partition_number):
        """Write one partition dataframe to disk as parquet.

        Args:
            partition_df: Partition rows to serialize.
            partition_number: Sequential partition number used in filename.
        """
        partition_path = os.path.join(self.output_file, f"partition_{partition_number}.parquet")
        partition_df.to_parquet(partition_path, index=False)
        self.saved_partitions += 1
        self.logger.info(
            f"Saved partition_{partition_number}.parquet with {len(partition_df):,} rows"
        )

    def _build_cell_buckets(self):
        """Create index buckets by `(source, domain)` cell.

        Returns:
            Dict where keys are `(source, domain)` tuples and values are lists
            of row indices from `self.text_df`.
        """
        buckets = {}
        for (source, domain), group in self.text_df.groupby(["__source", "__domain"], sort=False):
            buckets[(source, domain)] = list(group.index)
        return buckets

    @staticmethod
    def _remaining_row_count(buckets):
        """Return total number of indices left across all buckets."""
        return sum(len(v) for v in buckets.values())

    def _create_balanced_partitions(self, buckets, cell_proportions):
        """Generate the first balanced partitions using source-domain proportions.

        For up to `BALANCED_PARTITIONS` files, each partition is sampled to
        mirror global `(source, domain)` composition while respecting remaining
        rows in each cell bucket.

        Args:
            buckets: Mutable `(source, domain)` index buckets.
            cell_proportions: Global proportional targets per bucket key.

        Returns:
            Next partition id to continue numbering remaining partitions.
        """
        partition_id = 1
        max_balanced = self.BALANCED_PARTITIONS

        for _ in range(max_balanced):
            remaining = self._remaining_row_count(buckets)
            if remaining == 0:
                break

            part_size = min(self.PARTITION_SIZE, remaining)
            capacities = {cell: len(indices) for cell, indices in buckets.items()}
            target_counts = self._allocate_counts(part_size, cell_proportions, capacities)

            selected_idx = []
            for cell, count in target_counts.items():
                if count <= 0:
                    continue
                selected_idx.extend(buckets[cell][:count])
                del buckets[cell][:count]

            if not selected_idx:
                break

            partition_df = self.text_df.loc[selected_idx].copy()
            self._save_partition(partition_df, partition_id)
            partition_id += 1

        return partition_id

    def _create_remaining_partitions(self, buckets, start_partition_id, source_proportions):
        """Generate remaining partitions from leftover rows.

        Remaining rows are arranged by domain, then split into partition-sized
        chunks while keeping OJS/OpenAlex row counts close to global source
        proportions.

        Args:
            buckets: Remaining `(source, domain)` index buckets.
            start_partition_id: First partition number to use in this phase.
            source_proportions: Global source proportions keyed by source name.
        """
        # Arrange what remains by domain, then keep source-proportional splits per partition.
        remaining_idx = []
        for idx_list in buckets.values():
            remaining_idx.extend(idx_list)

        if not remaining_idx:
            return

        remaining_df = self.text_df.loc[remaining_idx].copy()
        remaining_df = remaining_df.sort_values(["__domain"]).reset_index(drop=False)

        source_indices = {
            "ojs": remaining_df.loc[remaining_df["__source"] == "ojs", "index"].tolist(),
            "openalex": remaining_df.loc[remaining_df["__source"] == "openalex", "index"].tolist(),
        }
        source_pos = {"ojs": 0, "openalex": 0}

        partition_id = start_partition_id
        while True:
            source_caps = {
                src: len(source_indices[src]) - source_pos[src]
                for src in source_indices
            }
            total_remaining = sum(source_caps.values())
            if total_remaining == 0:
                break

            part_size = min(self.PARTITION_SIZE, total_remaining)
            source_targets = self._allocate_counts(part_size, source_proportions, source_caps)

            selected_idx = []
            for source, count in source_targets.items():
                if count <= 0:
                    continue
                start = source_pos[source]
                end = start + count
                selected_idx.extend(source_indices[source][start:end])
                source_pos[source] = end

            if not selected_idx:
                break

            partition_df = self.text_df.loc[selected_idx].copy()
            partition_df = partition_df.sort_values(["__domain"]).reset_index(drop=True)
            self._save_partition(partition_df, partition_id)
            partition_id += 1

    def process_data(self):
        """Compute proportions and create all output partition files.

        This method orchestrates the two-stage partitioning strategy:
        balanced early partitions and domain-arranged remaining partitions.

        Raises:
            ValueError: If no input rows are available.
            Exception: Re-raises any processing error after logging.
        """
        self.logger.info("Processing data")
        try:
            if self.text_df is None or self.text_df.empty:
                raise ValueError("Input data is empty. Nothing to partition.")

            total_rows = len(self.text_df)
            source_counts = self.text_df["__source"].value_counts().to_dict()
            source_proportions = {
                key: value / total_rows
                for key, value in source_counts.items()
            }

            cell_counts = self.text_df.groupby(["__source", "__domain"]).size().to_dict()
            cell_proportions = {
                key: value / total_rows
                for key, value in cell_counts.items()
            }

            self.logger.info(f"Source proportions: {source_proportions}")
            self.logger.info(f"Total source-domain cells: {len(cell_proportions)}")

            buckets = self._build_cell_buckets()

            next_partition_id = self._create_balanced_partitions(
                buckets=buckets,
                cell_proportions=cell_proportions,
            )

            self._create_remaining_partitions(
                buckets=buckets,
                start_partition_id=next_partition_id,
                source_proportions=source_proportions,
            )

        except Exception as e:
            self.logger.error(f"Failed to process data: {e}")
            raise


    def save_data(self):
        """Log final save summary for the partitioning run.

        Partition files are written incrementally during processing; this method
        reports completion status and warns when no files were created.
        """
        self.logger.info(f"Saved {self.saved_partitions} partition files to {self.output_file}")
        try:
            if self.saved_partitions == 0:
                self.logger.warning("No partition file was generated.")

        except Exception as e:
            self.logger.error(f"Failed to save data: {e}")
            raise

    def run(self):
        """Execute the full pipeline: read, partition, and finalize logging."""
        self.logger.info("Starting the partition pipeline")
        self.read_data()
        self.process_data()
        self.save_data()
        self.logger.info("Partition pipeline completed successfully.")

# Example usage:
if __name__ == "__main__":

    if len(sys.argv) != 5:
        print("Usage: python 2_create_partitions.py <input_ojs_file1> <input_ojs_file2> <input_openalex_file> <output_file>")
        sys.exit(1)

    input_ojs_file1 = sys.argv[1]
    input_ojs_file2 = sys.argv[2]
    input_openalex_file = sys.argv[3]
    output_file = sys.argv[4]
    processor = Partitioner(input_ojs_file1=input_ojs_file1, input_ojs_file2=input_ojs_file2, input_openalex_file=input_openalex_file, output_file=output_file)
    processor.run()
