import os
import ast
import re
import pandas as pd
import openai
import logging
from collections import defaultdict

# Note: before running add the api key to the terminal session using:
# export OPENAI_API_KEY="your-openai-api-key"

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("topic_labeler.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class TopicLabeler:
    def __init__(self, data_path, output_path, openai_api_key=None, model="gpt-4o-mini"):
        self.data_path = data_path
        self.output_path = output_path
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        openai.api_key = self.openai_api_key
        self.representation_column = "Representation"
        self.existing_label_columns = []

        logger.info("TopicLabeler initialized with data path: %s and output path: %s", 
                    self.data_path, self.output_path)

    def load_data(self):
        """Load the CSV file containing the topic model results."""
        try:
            self.df = pd.read_csv(self.data_path)
            self._discover_columns()
            logger.info("Data loaded from %s. Shape: %s", self.data_path, self.df.shape)
        except Exception as e:
            logger.error("Failed to load data: %s", e)
            raise

    def generate_labels(self):
        """Generate useful and globally unique labels for each topic."""
        try:
            if not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is missing. Set it in your environment or pass openai_api_key.")

            labels = []
            used_labels = set()

            for _, row in self.df.iterrows():
                topic_id = row.get("Topic")
                if self._is_noise_topic(topic_id):
                    labels.append("Outlier/Noise")
                    continue

                label = self._generate_label_for_topic(row, used_labels)
                labels.append(label)
                used_labels.add(self._normalize_label(label))

            self.df["Label"] = labels
            self._resolve_duplicate_labels()
            logger.info("Labels generated and uniqueness pass completed.")
        except Exception as e:
            logger.error("Failed to generate labels: %s", e)
            raise

    def _discover_columns(self):
        """Detect the single relevant representation column and existing label columns."""
        if "Representation" in self.df.columns:
            self.representation_column = "Representation"
        else:
            representation_candidates = [
                col for col in self.df.columns if "representation" in col.lower()
            ]
            if not representation_candidates:
                raise ValueError("No representation column found in input data.")
            self.representation_column = representation_candidates[0]

        self.existing_label_columns = [
            col for col in self.df.columns
            if "label" in col.lower() and col.lower() != "label"
        ]

        logger.info("Representation column used: %s", self.representation_column)
        logger.info("Existing label columns considered: %s", self.existing_label_columns)

    def _chat(self, prompt, max_tokens=10, temperature=0.5):
        """Call chat completion with common settings."""
        response = openai.ChatCompletion.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You create concise, human-readable topic labels for topic models. "
                        "Prioritize specificity and avoid generic wording."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            max_tokens=max_tokens,
            n=1,
            stop=None,
            temperature=temperature
        )
        return response.choices[0].message["content"].strip()

    def _extract_terms(self, value):
        """Parse list-like representation strings into terms."""
        if pd.isna(value):
            return []
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]

        text = str(value).strip()
        if not text:
            return []

        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, list):
                return [str(v).strip() for v in parsed if str(v).strip()]
        except (ValueError, SyntaxError):
            pass

        return [token.strip(" []'\"") for token in text.split(",") if token.strip(" []'\"")]

    def _normalize_label(self, label):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", str(label).lower())).strip()

    def _clean_label(self, label):
        cleaned = str(label).strip().strip("\"'")
        cleaned = re.sub(r"\s+", " ", cleaned)
        cleaned = re.sub(r"\s*[-:;,.]+$", "", cleaned)
        return cleaned

    def _normalize_topic_id(self, topic_id):
        """Normalize topic IDs so 1 and 1.0 map to the same key."""
        if pd.isna(topic_id):
            return ""
        text = str(topic_id).strip()
        if text.endswith(".0"):
            text = text[:-2]
        return text

    def _is_noise_topic(self, topic_id):
        return self._normalize_topic_id(topic_id) == "-1"

    def _topic_payload(self, row):
        """Build full context for a topic from all available representations and labels."""
        representation_terms = self._extract_terms(row.get(self.representation_column))

        existing_labels = []
        for col in self.existing_label_columns:
            value = row.get(col)
            if pd.notna(value) and str(value).strip():
                existing_labels.append(f"{col}: {str(value).strip()}")

        topic_name = str(row.get("Name", "")).strip()
        return {
            "topic": row.get("Topic"),
            "name": topic_name,
            "representation_column": self.representation_column,
            "representation_terms": representation_terms,
            "existing_labels": existing_labels,
            "all_terms": representation_terms,
        }

    def _generate_label_for_topic(self, row, used_labels):
        """Generate a label for a single topic with awareness of previously used labels."""
        payload = self._topic_payload(row)
        used_preview = sorted(list(used_labels))[-30:]
        terms = payload["all_terms"][:15]
        reps = ", ".join(payload["representation_terms"][:10])
        existing = "\n".join([f"- {x}" for x in payload["existing_labels"]]) or "- None"
        blocked = ", ".join(used_preview) if used_preview else "None"

        prompt = (
            "Create one short English topic label (2-4 words).\n"
            "The label must be specific and human-readable.\n"
            "Do not reuse labels listed under BLOCKED LABELS.\n"
            "Return only the label text.\n\n"
            f"TOPIC ID: {payload['topic']}\n"
            f"TOPIC NAME FIELD: {payload['name'] or 'None'}\n"
            f"REPRESENTATION ({payload['representation_column']}): {reps or 'None'}\n"
            f"ALL KEY TERMS: {', '.join(terms) if terms else 'None'}\n"
            f"EXISTING LABEL CANDIDATES:\n{existing}\n"
            f"BLOCKED LABELS: {blocked}"
        )

        label = self._clean_label(self._chat(prompt, max_tokens=10, temperature=0.5))
        normalized = self._normalize_label(label)
        if (not normalized) or (normalized in used_labels):
            label = self._fallback_unique_label("General Topic", payload["all_terms"], used_labels)

        logger.info("Generated label for topic '%s': %s", payload["topic"], label)
        return label

    def _fallback_unique_label(self, base_label, terms, blocked):
        """Deterministic backup to guarantee uniqueness if model output collides."""
        cleaned_base = self._clean_label(base_label) or "General Topic"
        base_norm = self._normalize_label(cleaned_base)
        if base_norm and base_norm not in blocked:
            return cleaned_base

        unique_terms = []
        seen = set()
        for term in terms:
            norm_term = self._normalize_label(term)
            if norm_term and norm_term not in seen:
                unique_terms.append(term)
                seen.add(norm_term)

        for term in unique_terms[:8]:
            candidate = self._clean_label(f"{cleaned_base} {term.title()}")
            if self._normalize_label(candidate) not in blocked:
                return candidate

        suffix = 2
        while True:
            candidate = f"{cleaned_base} {suffix}"
            if self._normalize_label(candidate) not in blocked:
                return candidate
            suffix += 1

    def _resolve_duplicate_labels(self, max_rounds=3):
        """Resolve remaining collisions by relabeling duplicate groups together."""
        for round_idx in range(max_rounds):
            label_groups = defaultdict(list)
            for idx, row in self.df.iterrows():
                topic_id = row.get("Topic")
                if self._is_noise_topic(topic_id):
                    continue
                normalized = self._normalize_label(row.get("Label", ""))
                if normalized:
                    label_groups[normalized].append(idx)

            duplicate_groups = [group for group in label_groups.values() if len(group) > 1]
            if not duplicate_groups:
                logger.info("No duplicate labels found after round %s.", round_idx + 1)
                return

            logger.info("Duplicate resolution round %s: %s duplicate groups.", round_idx + 1, len(duplicate_groups))
            for group_indices in duplicate_groups:
                self._relabel_duplicate_group(group_indices)

        logger.warning("Duplicate labels may still remain after maximum rounds.")

    def _relabel_duplicate_group(self, group_indices):
        """Ask the model to create distinct labels for a collision group."""
        reserved = set()
        for idx, row in self.df.iterrows():
            if idx not in group_indices:
                norm = self._normalize_label(row.get("Label", ""))
                if norm:
                    reserved.add(norm)

        topic_blocks = []
        for idx in group_indices:
            row = self.df.loc[idx]
            payload = self._topic_payload(row)
            reps = ", ".join(payload["representation_terms"][:8]) or "None"
            topic_blocks.append(
                f"Topic {payload['topic']}\n"
                f"Current label: {self.df.at[idx, 'Label']}\n"
                f"Name field: {payload['name'] or 'None'}\n"
                f"Representation ({payload['representation_column']}): {reps}\n"
                f"Key terms: {', '.join(payload['all_terms'][:12]) or 'None'}"
            )

        prompt = (
            "You must replace duplicated topic labels with distinct alternatives.\n"
            "Rules:\n"
            "1) Return one line per topic in this exact format: <topic_id>\t<label>\n"
            "2) Label must be 2-4 English words and specific to the topic.\n"
            "3) Every label must be unique and must not match reserved labels.\n"
            "4) Return lines only, no explanations.\n\n"
            f"Reserved labels: {', '.join(sorted(reserved)) or 'None'}\n\n"
            "Topics to relabel:\n"
            + "\n\n".join(topic_blocks)
        )

        raw = self._chat(prompt, max_tokens=10, temperature=0.5)
        proposed = {}
        for line in raw.splitlines():
            if "\t" not in line:
                continue
            topic_id, label = line.split("\t", 1)
            topic_id = self._normalize_topic_id(topic_id.strip().replace("Topic", "").strip())
            proposed[topic_id] = self._clean_label(label)

        blocked = set(reserved)
        for idx in group_indices:
            row = self.df.loc[idx]
            topic_id = self._normalize_topic_id(row.get("Topic"))
            payload = self._topic_payload(row)
            candidate = proposed.get(topic_id, row.get("Label", "General Topic"))
            if not candidate or self._normalize_label(candidate) in blocked:
                candidate = self._fallback_unique_label(candidate or "General Topic", payload["all_terms"], blocked)

            self.df.at[idx, "Label"] = candidate
            blocked.add(self._normalize_label(candidate))
            logger.info("Updated duplicate label for topic %s -> %s", topic_id, candidate)

    def save_results(self):
        """Save the labeled topics to a CSV file."""
        try:
            self.df.to_csv(self.output_path, index=False)
            logger.info("Results saved to %s", self.output_path)
        except Exception as e:
            logger.error("Failed to save results: %s", e)
            raise

# Example usage
if __name__ == "__main__":
    data_path = "../../job_outputs/merged_model_0.99/merged_topic_info.csv"
    output_path = "../../job_outputs/merged_model_0.99/unique_labeled_topic_info.csv"
    openai_api_key = os.getenv("OPENAI_API_KEY")

    labeler = TopicLabeler(data_path, output_path, openai_api_key)
    labeler.load_data()
    labeler.generate_labels()
    labeler.save_results()
