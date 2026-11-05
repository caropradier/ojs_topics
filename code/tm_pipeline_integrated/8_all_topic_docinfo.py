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

sys.setrecursionlimit(10**6)

class TopicModelingPipeline:
    def __init__(self, data_path,  model_folder):
        self.data_path = data_path
        self.model_folder = model_folder
        self.log_folder = model_folder
        self.df = None
        self.texts = None
        self.restored_model = None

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


    def load_data_in_chunks(self):
        """
        Loads data in chunks from specified existing and new data paths, concatenates them, 
        and stores the combined data in the instance variable `self.df_ojs`. Additionally, 
        extracts text data from the combined DataFrame and stores it in `self.texts`.
        The method performs the following steps:
        1. Logs the start of the data loading process.
        2. Loads existing data from the specified path in chunks, concatenates them into a single DataFrame, 
           and logs the success or failure of this operation.
        3. Extracts text data from the combined DataFrame and stores it in `self.texts`.
        4. Logs the success of the entire data loading process and the number of texts loaded.
        If any step fails, an error message is logged.
        Raises:
            Exception: If there is an error during the data loading process.
        """
        try:

            # Load OpenAlex data
            try:
                self.logger.info(f"Loading data from: {self.data_path}")

                file_paths = [os.path.join(self.data_path, f"partition_{i}.parquet") for i in range(1, 34)]
                data_frames = [pd.read_parquet(file_path) for file_path in file_paths]
                self.df = pd.concat(data_frames, ignore_index=True)
                del data_frames  # Remove data_frames to free up memory
                gc.collect()  # Force garbage collection
                self.df = self.df[['Pub_ID', 'text']]

                self.logger.info("Data loaded successfully")
            except Exception as e:  
                self.logger.error(f"Error loading data: {e}")
            
            self.texts = self.df.text.values

            self.logger.info(f"Data loaded successfully. Number of texts: {len(self.texts)}")
    
        except Exception as e:
            self.logger.error(f"Error loading data: {e}")

    def load_model(self):
        try:
            self.logger.info("Loading model from: {}".format(self.model_folder))
            self.restored_model = BERTopic.load(self.model_folder,embedding_model=self.sentence_model)
            self.logger.info("Existing model loaded successfully")
        except Exception as e:
            self.logger.error("Error loading model: {}".format(e))


    def save_document_topics_in_chunks(self, file_path, chunk_size=5000000):
        try:
            self.logger.info("Saving document topics to file in chunks: {}".format(file_path))
            document_info = self.get_document_info()

            # Combine the necessary columns
            doc_topic_df = pd.concat([self.df[['Pub_ID']], 
                                      document_info[['Topic']]], 
                                      axis=1)
            doc_topic_df['Pub_ID'] = doc_topic_df['Pub_ID'].astype(str)


            writer = None

            for start_row in range(0, len(doc_topic_df), chunk_size):
                end_row = start_row + chunk_size
                chunk = doc_topic_df.iloc[start_row:end_row]
                table = pa.Table.from_pandas(chunk)

                if writer is None:
                    writer = pq.ParquetWriter(file_path, table.schema)

                writer.write_table(table)
                self.logger.info(f"Saved document topics chunk rows {start_row} to {end_row} to {file_path}")

            if writer is not None:
                writer.close()
                self.logger.info(f"Finished saving all document topics chunks to {file_path}")
        
        except Exception as e:
            self.logger.error("Error saving document topics in chunks: {}".format(e))
            raise


    def run_pipeline(self):
        try:
            model_save_path = os.path.join(self.log_folder)
            document_topics_file = os.path.join(self.log_folder, f"merged_document_topics.parquet")

            self.logger.info("Starting pipeline")
            self.load_data_in_chunks()
            #self.sentence_model = SentenceTransformer("sentence-transformers/LaBSE")
            self.sentence_model = SentenceTransformer("../../../models/labse")
            self.load_model()
            self.save_document_topics_in_chunks(file_path=document_topics_file)
            self.logger.info("Pipeline completed successfully. Model saved in: {}".format(model_save_path))
        except Exception as e:
            self.logger.error("Error in pipeline execution: {}".format(e))

    def get_document_info(self):
        try:
            self.logger.info("Getting document info")
            return self.restored_model.get_document_info(self.texts)
        except Exception as e:
            self.logger.error("Error getting document info: {}".format(e))

if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) != 3:
        print("Usage: python topic_modeling_pipeline.py <data_path> <model_folder>")
        sys.exit(1)

    data_path = sys.argv[1]
    model_folder = sys.argv[2]
    pipeline = TopicModelingPipeline(data_path=data_path, model_folder=model_folder)
    pipeline.run_pipeline()
