import pandas as pd
import numpy as np
from sklearn.decomposition import PCA
from umap import UMAP
from sklearn.preprocessing import StandardScaler
from sklearn.feature_extraction.text import CountVectorizer
from sentence_transformers import SentenceTransformer
from bertopic import BERTopic
import os
import logging
import sys
import pyarrow.parquet as pq
import pyarrow as pa
import gc

sys.setrecursionlimit(10**6)

class TopicModelingPipeline:
    def __init__(self, min_similarity):
        self.model_folder = f"../../job_outputs/merged_model_{min_similarity}"
        self.min_similarity = min_similarity
        self.log_folder = self.model_folder
        self.restored_model = None
        self.model_embeddings = None
        self.coordinates = None
        self.umap_model = None
        self.pca_model = None
        self.df = None
        self.normalized_embeddings = None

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

    def load_model(self):
        """
        Loads a pre-trained BERTopic model from the specified model folder.

        This method attempts to load an existing BERTopic model using the path 
        provided in `self.model_folder`. If successful, the model is restored 
        and assigned to `self.restored_model`. If an error occurs during the 
        loading process, an error message is logged.

        Raises:
            Exception: If there is an error loading the model, the exception 
            is caught and an error message is logged.

        Logs:
            Info: Logs the start and successful completion of the model loading process.
            Error: Logs any errors encountered during the model loading process.
        """
        try:
            self.logger.info("Loading model from: {}".format(self.model_folder))
            self.restored_model = BERTopic.load(self.model_folder,embedding_model=self.sentence_model)
            self.logger.info("Existing model loaded successfully")
        except Exception as e:
            self.logger.error("Error loading model: {}".format(e))

    def initialize_pca_model(self):
        """
        Initializes the PCA (Principal Component Analysis) model with a specified number of components.

        This method sets up the PCA model with 50 components and logs the initialization process.
        If an error occurs during the initialization, it logs the error message.

        Raises:
            Exception: If there is an error during the initialization of the PCA model.
        """
        try:
            self.logger.info("Initializing PCA model")
            self.pca_model = PCA(
                n_components= 200
            )
            self.logger.info("PCA model initialized successfully")
        except Exception as e:
            self.logger.error("Error initializing PCA model: {}".format(e))
    

    def initialize_umap_model(self):
        """
        This method sets up the UMAP model with the following parameters:
            - n_neighbors: 10
            - n_components: 2
            - min_dist: 0.001
            - metric: "cosine"
            - random_state: 1234
            - n_jobs: 10
            - low_memory: True

        Logs the initialization process and handles any exceptions that may occur during the initialization.

        Raises:
            Exception: If there is an error during the initialization of the UMAP model, it logs the error message.
        """
        try:
            self.logger.info("Initializing UMAP model")
            self.umap_model = UMAP(
                n_neighbors=50,
                n_components=2,
                min_dist=0.01,
                metric="cosine",
                random_state=1234,
                n_jobs=10,
                low_memory=True
            )
            self.logger.info("UMAP model initialized successfully")
        except Exception as e:
            self.logger.error("Error initializing UMAP model: {}".format(e))
    
    def get_coordinates(self):
        """
        Computes and stores the coordinates for the topic embeddings using PCA and UMAP.
        This method retrieves the topic embeddings from the restored model, applies PCA 
        to reduce the dimensionality, and then applies UMAP to further reduce the 
        dimensionality and obtain the final coordinates. The coordinates are stored 
        in the `self.coordinates` attribute.
        Raises:
            Exception: If there is an error during the computation of coordinates, 
                       an error message is logged and the exception is raised.
        """
        try:
            self.logger.info("Getting coordinates")
            self.model_embeddings = self.restored_model.topic_embeddings_
            self.logger.info("Topic embeddings retrieved")
            self.logger.info("Normalizing embeddings")
            scaler = StandardScaler()
            self.normalized_embeddings = scaler.fit_transform(self.model_embeddings)
            pca = self.pca_model.fit_transform(self.normalized_embeddings)
            explained_variance_sum = self.pca_model.explained_variance_ratio_.sum()
            self.logger.info("PCA transformation completed. Explained variance ratio sum: {:.6f}".format(explained_variance_sum))
            self.coordinates = self.umap_model.fit_transform(pca)
            self.logger.info("UMAP transformation completed")
        
        except Exception as e:
            self.logger.error("Error getting coordinates: {}".format(e))
            raise


    def save_coordinates(self, file_path):
        """
        Save the topic coordinates to a CSV file.
        This method converts the coordinates stored in the instance to a pandas DataFrame
        and saves it to the specified file path in CSV format. If an error occurs during
        the process, it logs the error and raises an exception.
        Args:
            file_path (str): The path to the file where the coordinates will be saved.
        Raises:
            Exception: If there is an error during the saving process.
        """
        try:
            self.logger.info("Saving coordinates to file: {}".format(file_path))
            self.df = pd.DataFrame(self.coordinates, columns=['x', 'y'])
            self.df.to_csv(file_path, index=False)
        
        except Exception as e:
            self.logger.error("Error saving coordinates: {}".format(e))
            raise


    def run_pipeline(self):
        try:
            model_save_path = os.path.join(self.log_folder)
            coordinates_file = os.path.join(self.log_folder, f"topic_coordinates_umap.csv")

            self.logger.info("Starting pipeline")
            #self.sentence_model = SentenceTransformer("sentence-transformers/LaBSE")
            self.sentence_model = SentenceTransformer("../../../models/labse")
            self.load_model()
            self.initialize_pca_model()
            self.initialize_umap_model()
            self.get_coordinates()
            self.save_coordinates(file_path=coordinates_file)
            self.logger.info("Pipeline completed successfully. Coordinates saved in: {}".format(model_save_path))
        except Exception as e:
            self.logger.error("Error in pipeline execution: {}".format(e))



if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) != 2:
        print("Usage: python topic_modeling_pipeline.py <min_similarity>")
        sys.exit(1)

    min_similarity = float(sys.argv[1])
    pipeline = TopicModelingPipeline(min_similarity = min_similarity)
    pipeline.run_pipeline()
