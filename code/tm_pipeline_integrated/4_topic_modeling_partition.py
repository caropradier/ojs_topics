import pandas as pd
import numpy as np
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import CountVectorizer
from umap import UMAP
from sentence_transformers import SentenceTransformer
from hdbscan import HDBSCAN
from bertopic import BERTopic
from bertopic.representation import KeyBERTInspired
import os
import logging
import sys
from threadpoolctl import threadpool_limits
from nltk.corpus import stopwords
import pyarrow.parquet as pq
import pyarrow as pa

sys.setrecursionlimit(10**6)

class TopicModelingPipeline:
    def __init__(self, partition, min_cluster_size=100):
        self.partition = str(partition)

        ####Documents
        self.data_path = f"../../job_outputs/partitions/partition_{self.partition}.parquet"

        ####Embeddings
        self.embeddings_path = f"../../job_outputs/embeddings/embedding_{self.partition}.parquet"

        self.min_cluster_size = int(min_cluster_size)

        ####Topic Model
        self.log_folder = f"../../job_outputs/topic_model_partitions"



        self.df = None
        self.embeddings = None
        self.texts = None
        self.pca_embeddings = None
        self.umap_model = None
        self.vectorizer_model = None
        self.hdbscan_model = None
        self.topic_model = None
        self.disciplines = None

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
        log_file = os.path.join(self.log_folder, f"pipeline_{self.partition}.log")  # Define log file path
        fh = logging.FileHandler(log_file)  # File handler for logging to file
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)  # Add file handler to logger

    def load_data(self):
        try:
            self.logger.info("Loading data from: {}".format(self.data_path))
            self.df = pd.read_parquet(self.data_path)
            self.texts = self.df.text.values
            self.disciplines = self.df['domainid'].values
            self.logger.info("Data loaded successfully. Number of texts: {}".format(len(self.texts)))
        except Exception as e:
            self.logger.error("Error loading data: {}".format(e))

    def load_embeddings(self):
        """
        Load embeddings from a parquet file specified by `self.embeddings_path`.
        This method attempts to read embeddings from a parquet file into a pandas DataFrame,
        converts the DataFrame to a NumPy array, and assigns it to `self.embeddings`.
        It also logs the process, including the shape of the loaded embeddings.
        Raises:
            Exception: If there is an error during the loading process, it logs the error message.
        """
        try:
            self.logger.info("Loading embeddings from: {}".format(self.embeddings_path))
            embeddings_df = pd.read_parquet(self.embeddings_path)
        
            # Convert DataFrame to NumPy array
            self.embeddings = embeddings_df.values
        
            # Ensure the shape is as expected
            self.logger.info("Embeddings loaded successfully. Shape: {}".format(self.embeddings.shape))
        except Exception as e:
            self.logger.error("Error loading embeddings: {}".format(e))

    def preprocess_embeddings(self):
        """
        Preprocesses the embeddings by applying rescaling and then PCA for dimensionality reduction.

        This method performs the following steps:
        1. Logs the start of the preprocessing.
        2. Rescales the original embeddings.
        3. Limits the number of threads to 1 for the PCA computation.
        4. Applies PCA to reduce the rescaled embeddings to 10 components.
        5. Logs any errors encountered during the process.

        Attributes:
            self.embeddings (numpy.ndarray): The original embeddings to be processed.
            self.pca_embeddings (numpy.ndarray): The PCA-transformed embeddings from rescaled input.
            self.logger (logging.Logger): Logger for logging information and errors.

        Raises:
            Exception: If an error occurs during the preprocessing of embeddings.
        """
        try:
            self.logger.info("Preprocessing embeddings")
            with threadpool_limits(limits=1):
                self.pca_embeddings = self.rescale(PCA(n_components=5).fit_transform(self.embeddings))
        except Exception as e:
            self.logger.error("Error preprocessing embeddings: {}".format(e))

    def rescale(self, x, inplace=False):
        """
        Rescales the input array `x` by dividing it by the standard deviation of its first column multiplied by 10000.

        Parameters:
        x (array-like): The input array to be rescaled.
        inplace (bool, optional): If True, the rescaling is done in-place. If False, a copy of the array is rescaled. Default is False.

        Returns:
        array-like: The rescaled array.

        Raises:
        Exception: If an error occurs during rescaling, it logs the error message.
        """
        try:
            self.logger.info("Rescaling embeddings")
            if not inplace:
                x = np.array(x, copy=True)
            x /= np.std(x[:, 0]) * 10000
            return x
        except Exception as e:
            self.logger.error("Error rescaling embeddings: {}".format(e))

    def initialize_umap_model(self):
        """
        Initializes the UMAP model with predefined parameters.

        This method sets up the UMAP (Uniform Manifold Approximation and Projection) model 
        with specific parameters such as number of neighbors, number of components, minimum 
        distance, metric, initial embeddings, random state, number of jobs, and memory usage.

        Raises:
        Exception: If there is an error during the initialization of the UMAP model, 
                   it logs the error message.
        """
        try:
            self.logger.info("Initializing UMAP model")
            self.umap_model = UMAP(
                n_neighbors=50,
                n_components=5,
                min_dist=0.01,
                metric="cosine",
                init=self.pca_embeddings,
                random_state=1234,
                n_jobs=10,
                low_memory=True
            )
        except Exception as e:
            self.logger.error("Error initializing UMAP model: {}".format(e))

    def initialize_vectorizer_model(self):
        """
        Initializes the CountVectorizer model with custom stopwords and specified parameters.

        This method sets up the CountVectorizer model for text processing. It includes a custom list of stopwords
        to be excluded during the vectorization process. The vectorizer is configured to consider unigrams and bigrams,
        and it filters terms based on document frequency thresholds.

        Raises:
        Exception: If there is an error during the initialization of the CountVectorizer model, it logs the error message.
        """
        try:
            self.logger.info("Initializing CountVectorizer model")
            config_stopwords = self.load_config_stopwords()
            custom_stopwords = stopwords.words(stopwords.fileids()) + config_stopwords
            custom_stopwords = sorted(set(custom_stopwords))

            self.vectorizer_model = CountVectorizer(ngram_range=(1, 2), stop_words=custom_stopwords,
                                                    max_df=0.8, min_df=0.001)
        except Exception as e:
            self.logger.error("Error initializing CountVectorizer model: {}".format(e))

    def load_config_stopwords(self):
        config_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "config", "stopwords.config")
        )
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Stopwords config file not found: {config_path}")

        with open(config_path, "r", encoding="utf-8") as file_handle:
            config_stopwords = [line.strip() for line in file_handle if line.strip() and not line.startswith("#")]

        self.logger.info(
            "Loaded %s custom stopwords from config: %s",
            len(config_stopwords),
            config_path,
        )
        return config_stopwords

    def initialize_hdbscan_model(self):
        """
        Initializes the HDBSCAN model with the specified parameters.

        This method sets up the HDBSCAN model using the parameters defined in the class attributes.
        It logs the initialization process and handles any exceptions that may occur during the setup.

        Raises:
        Exception: If there is an error during the initialization of the HDBSCAN model, it logs the error message.
        """
        try:
            self.logger.info("Initializing HDBSCAN model")
            self.hdbscan_model = HDBSCAN(min_cluster_size=self.min_cluster_size, min_samples=10, metric='euclidean',
                                         cluster_selection_epsilon=0.05, cluster_selection_method='leaf', prediction_data=True,
                                         core_dist_n_jobs=16, memory='tmp/')
        except Exception as e:
            self.logger.error("Error initializing HDBSCAN model: {}".format(e))
    
    def initialize_KeyBERTInspired(self):
        """
        Initializes the KeyBERTInspired model and assigns it to the representation_model attribute.
        
        This method logs the initialization process and handles any exceptions that may occur during 
        the initialization. If an error occurs, it logs the error message.
        
        Raises:
            Exception: If there is an error during the initialization of the KeyBERTInspired model.
        """
        try:
            self.logger.info("Initializing KeyBERTInspired model")
            self.representation_model = KeyBERTInspired()
        except Exception as e:
            self.logger.error("Error Initializing KeyBERTInspired model: {}".format(e))

    def fit_topic_model(self):
        """
        Fits a semi-supervised BERTopic model to the provided texts and embeddings.
        This method initializes and fits a BERTopic model using the provided parameters and data. 
        It also handles outliers by reducing them and updating the topics accordingly.
        Attributes:
            self.logger (Logger): Logger instance for logging information and errors.
            self.topic_model (BERTopic): Instance of the BERTopic model.
            self.min_cluster_size (int): Minimum size of the clusters.
            self.sentence_model (Any): Pre-trained sentence embedding model.
            self.vectorizer_model (Any): Vectorizer model for text vectorization.
            self.hdbscan_model (Any): HDBSCAN model for clustering.
            self.umap_model (Any): UMAP model for dimensionality reduction.
            self.representation_model (Any): Model for topic representation.
            self.texts (List[str]): List of texts to be used for topic modeling.
            self.embeddings (List[Any]): List of embeddings corresponding to the texts.
        Raises:
            Exception: If an error occurs during the fitting process, it is logged and raised.
        """
        try:
            self.logger.info("Fitting semi-supervised BERTopic model")
            self.topic_model = BERTopic(verbose=True, min_topic_size=self.min_cluster_size,
                                        embedding_model=self.sentence_model, low_memory=True, calculate_probabilities=False,
                                        vectorizer_model=self.vectorizer_model, hdbscan_model=self.hdbscan_model,
                                        umap_model=self.umap_model, representation_model=self.representation_model)
            topics, probabilities = self.topic_model.fit_transform(self.texts, self.embeddings, y=self.disciplines)
            
            new_topics = self.topic_model.reduce_outliers(self.texts, topics, strategy="embeddings", threshold=0.5)
            self.topic_model.update_topics(self.texts, topics=new_topics, vectorizer_model=self.vectorizer_model)
        except Exception as e:
            self.logger.error("Error fitting BERTopic model: {}".format(e))

    def save_topic_model(self, save_path):
        """
        Save the BERTopic model to the specified path.

        Parameters:
        save_path (str): The file path where the BERTopic model will be saved.

        This method attempts to save the BERTopic model using the specified path.
        It logs the process and handles any exceptions that may occur during saving.

        Raises:
        Exception: If there is an error during the saving process, it will be logged.
        """
        try:
            self.logger.info("Saving BERTopic model to: {}".format(save_path))
            self.topic_model.save(save_path, serialization='safetensors', save_ctfidf=True, save_embedding_model=self.sentence_model)
        except Exception as e:
            self.logger.error("Error saving BERTopic model: {}".format(e))
    
    def save_topic_info(self, file_path):
        """
        Save the topic information to a CSV file.

        Parameters:
        file_path (str): The path to the file where the topic information will be saved.

        Raises:
        Exception: If there is an error during the saving process, it will be logged.
        """
        try:
            self.logger.info("Saving topic info to file: {}".format(file_path))
            topic_info = self.get_topic_info()
            topic_info.to_csv(file_path, index=False)
        except Exception as e:
            self.logger.error("Error saving topic info: {}".format(e))

    def run_pipeline(self):
        try:
            model_save_path = os.path.join(self.log_folder, f"topic_model_{self.partition}")
            topic_info_file = os.path.join(self.log_folder, f"topic_info_{self.partition}.csv")

            self.logger.info("Starting pipeline")
            self.load_data()
            #self.sentence_model = SentenceTransformer("sentence-transformers/LaBSE")
            self.sentence_model = SentenceTransformer("../../../models/labse")
            self.load_embeddings()
            self.preprocess_embeddings()
            self.initialize_vectorizer_model()
            self.initialize_hdbscan_model()
            self.initialize_umap_model()
            self.initialize_KeyBERTInspired()
            self.fit_topic_model()
            self.save_topic_model(model_save_path)
            self.save_topic_info(topic_info_file)
            self.logger.info("Pipeline completed successfully. Model saved in: {}".format(model_save_path))
        except Exception as e:
            self.logger.error("Error in pipeline execution: {}".format(e))

    def get_topic_info(self):
        try:
            self.logger.info("Getting topic info")
            return self.topic_model.get_topic_info()
        except Exception as e:
            self.logger.error("Error getting topic info: {}".format(e))

if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) != 2:
        print("Usage: python topic_modeling_pipeline.py <partition>")
        sys.exit(1)

    partition = sys.argv[1]
    pipeline = TopicModelingPipeline(partition=partition)
    pipeline.run_pipeline()