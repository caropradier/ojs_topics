import pandas as pd
import numpy as np
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import CountVectorizer
from sentence_transformers import SentenceTransformer
from bertopic import BERTopic
import os
import logging
import sys
import pyarrow.parquet as pq
import pyarrow as pa
from itertools import combinations
from collections import defaultdict
import gc
import langid as lid

sys.setrecursionlimit(10**6)

class TopicModelingPipeline:
    def __init__(self, data_path):
        self.data_path = data_path
        self.log_folder = data_path
        self.df = None
        self.texts = None

        # Initialize logger
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        # Log to console
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        ch.setFormatter(formatter)
        self.logger.addHandler(ch)

        # Log to file
        log_file = os.path.join(self.log_folder, f"pipeline.log")  # Define log file path
        fh = logging.FileHandler(log_file)  # File handler for logging to file
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)  # Add file handler to logger


  


    def infer_language_and_save(self, output_filename='doc_languages.parquet'):
        """Infer language for texts in each partition and save a single parquet table
        with columns Pub_ID and language. Processes partition files one-by-one to
        keep memory usage low and appends to a single Parquet file.
        """
        self.logger.info("Starting language inference and saving to parquet")

        file_paths = [os.path.join(self.data_path, f"partition_{i}.parquet") for i in range(1, 34)]
        out_path = os.path.join(self.data_path, output_filename)

        writer = None
        total_rows = 0

        for file_path in file_paths:
            if not os.path.exists(file_path):
                self.logger.warning(f"File not found, skipping: {file_path}")
                continue
            try:
                df_chunk = pd.read_parquet(file_path, columns=['Pub_ID', 'text'])
            except Exception as e:
                self.logger.error(f"Error reading {file_path}: {e}")
                continue

            # Ensure strings
            texts = df_chunk['text'].astype(str)
            self.logger.info(f"Data loaded successfully. Number of texts: {len(texts)}")

            # Infer languages
            languages = texts.apply(lambda t: lid.classify(str(t))[0])

            df_out = pd.DataFrame({'Pub_ID': df_chunk['Pub_ID'].values, 'language': languages.values})

            # Convert to pyarrow table and write (append via ParquetWriter)
            table = pa.Table.from_pandas(df_out, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(out_path, table.schema)
            writer.write_table(table)

            total_rows += len(df_out)
            self.logger.info(f"Processed {file_path}: {len(df_out)} rows")

            # cleanup
            del df_chunk, df_out, table, texts, languages
            gc.collect()

        if writer is not None:
            writer.close()
            self.logger.info(f"Wrote {total_rows} rows to {out_path}")
        else:
            self.logger.error("No data written - check input partition files")



    
     


    def run_pipeline(self):
        try:
            self.logger.info("Starting pipeline")

            # Infer language and save single parquet table
            self.infer_language_and_save()
            
            self.logger.info("Pipeline completed successfully.")
        except Exception as e:
            self.logger.error("Error in pipeline execution: {}".format(e))



if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) != 2:
        print("Usage: python topic_modeling_pipeline.py <data_path>")
        sys.exit(1)

    data_path = sys.argv[1]
    pipeline = TopicModelingPipeline(data_path=data_path)
    pipeline.run_pipeline()
