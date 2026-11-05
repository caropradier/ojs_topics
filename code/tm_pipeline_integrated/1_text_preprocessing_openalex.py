import os
import pandas as pd
import logging
from datetime import datetime
import sys
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


from document_cleaning import DocumentCleaner


sys.setrecursionlimit(10**6)

class TextProcessor:
    def __init__(self, input_file, output_file):
        self.input_file = input_file
        self.output_file = f"{output_file}/clean_data.parquet"
        self.log_folder = '../../data/logs'
        self.text_df = None
        self.cleaner = DocumentCleaner()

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
        log_file = os.path.join(self.log_folder, 'text_processor_openalex.log')  # Define log file path
        fh = logging.FileHandler(log_file)  # File handler for logging to file
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)  # Add file handler to logger

    def read_data(self):
        self.logger.info(f"Reading data from folder {self.input_file}")
        try:
            # Get all parquet files in the folder
            parquet_files = [f for f in os.listdir(self.input_file) if f.endswith('.parquet')]
        
            if not parquet_files:
                raise ValueError(f"No parquet files found in {self.input_file}")
        
            self.logger.info(f"Found {len(parquet_files)} parquet files to process")

            # Read and concatenate all parquet files
            dataframes = []
            for file in parquet_files:
                file_path = os.path.join(self.input_file, file)
                self.logger.info(f"Reading {file}")
                df = pd.read_parquet(file_path)
                dataframes.append(df)
        
        # Concatenate all dataframes
            self.text_df = pd.concat(dataframes, ignore_index=True)
            self.text_df.rename(columns={'id': 'Pub_ID', 'domain': 'domainid'}, inplace=True)
            #drop duplicates using Pub_ID
            before_dedup = len(self.text_df)
            self.text_df = self.text_df.drop_duplicates(subset=['Pub_ID'])
            after_dedup = len(self.text_df)
            self.logger.info(f"Dropped {before_dedup - after_dedup} duplicate records based on Pub_ID. Remaining records: {after_dedup}")
           
            self.logger.info(f"Successfully loaded {len(self.text_df)} records.")
            self.logger.info(f"Columns in the data: {self.text_df.columns.tolist()}")
            self.logger.info(f"First 3 rows of the data:\n{self.text_df.head(3)}")
        except Exception as e:
            self.logger.error(f"Failed to read data: {e}")
            raise

    def process_data(self):
        self.logger.info("Processing data")
        try:
            # Apply transformations to self.text_df
            self.text_df['title'] = self.text_df['title'].fillna('')
            self.text_df['abstract'] = self.text_df['abstract'].fillna('')
            self.text_df['text'] = self.text_df['title'].astype(str) + " " + self.text_df['abstract'].astype(str)
            self.logger.info("Concatenated 'title' and 'abstract' into a new 'text' column.")

            quality_df = self.cleaner.clean_series(self.text_df['text'])
            self.text_df['text'] = quality_df['clean_text']
            self.text_df['doc_quality_label'] = quality_df['doc_quality_label']
            self.text_df['doc_quality_score'] = quality_df['doc_quality_score']
            self.text_df['doc_quality_reasons'] = quality_df['doc_quality_reasons']

            before_drop = len(self.text_df)
            self.text_df = self.text_df[self.text_df['doc_quality_label'] != 'drop'].copy()
            dropped_rows = before_drop - len(self.text_df)
            self.logger.info(f"Document quality filtering removed {dropped_rows} low-quality records.")

            required_columns = ['Pub_ID', 'domainid', 'text']
            missing_columns = [column for column in required_columns if column not in self.text_df.columns]
            if missing_columns:
                raise KeyError(f"Missing required columns after preprocessing: {missing_columns}")

            self.text_df = self.text_df[required_columns].copy()
            self.logger.info("Kept only required columns: Pub_ID, domainid, text.")
        except Exception as e:
            self.logger.error(f"Failed to process data: {e}")
            raise


    def save_data(self):
        self.logger.info(f"Saving processed data to {self.output_file}")
        try:
            table = pa.Table.from_pandas(self.text_df, preserve_index=False)
            pq.write_table(table, self.output_file)
            self.logger.info(f"Data saved successfully to {self.output_file} with {len(self.text_df)} records.")
        except Exception as e:
            self.logger.error(f"Failed to save data: {e}")
            raise

    def run(self):
        self.logger.info("Starting the text processing pipeline")
        self.read_data()
        self.process_data()
        self.save_data()
        self.logger.info("Text processing pipeline completed successfully.")

# Example usage:
if __name__ == "__main__":

    if len(sys.argv) != 3:
        print("Usage: python 1_text_preprocessing_openalex.py <input_file> <output_file>")
        sys.exit(1)

    input_file = sys.argv[1]
    output_file = sys.argv[2]
    processor = TextProcessor(input_file=input_file, output_file=output_file)
    processor.run()
