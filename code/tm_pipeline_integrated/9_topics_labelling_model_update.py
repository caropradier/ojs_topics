import json
import os
import pandas as pd
import openai
import logging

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

class topicLabeler:
    def __init__(self, data_path, output_path, openai_api_key=None):
        self.data_path = data_path
        self.output_path = output_path
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        openai.api_key = self.openai_api_key
        #self.client = openai.OpenAI(api_key=self.openai_api_key)

        logger.info("topicLabeler initialized with data path: %s and output path: %s", 
                    self.data_path, self.output_path)

    def load_data(self):
        """Load the CSV file containing the topic model results."""
        try:
            self.df = pd.read_csv(self.data_path)
            logger.info("Data loaded from %s. Shape: %s", self.data_path, self.df.shape)
        except Exception as e:
            logger.error("Failed to load data: %s", e)
            raise

    def generate_labels(self):
        """Generate unique short labels for all topics in a single request."""
        try:
            topics = [
                {
                    "topic_id": row["topic"],
                    "representation": row["representation"],
                }
                for row in self.df.to_dict("records")
            ]
            topic_ids = [topic["topic_id"] for topic in topics]
            if len(set(topic_ids)) != len(topic_ids):
                raise ValueError("Topic IDs must be unique to map labels back to their representations.")

            prompt = (
                "Create a short, accurate label in English (2-3 words) for every "
                "topic in the JSON input. Read all topic representations together "
                "so the labels distinguish the topics from one another. For each "
                "result, copy the exact topic_id from the input item whose "
                "representation you used; never move a label to another topic_id. "
                "Every label must be unique, including when compared without regard "
                "to case or extra whitespace.\n\n"
                "Return only a valid JSON array with one object per topic. Each "
                "object must have an integer topic_id and a string label. Include "
                "every topic_id exactly once and do not add other fields.\n\n"
                f"Topics:\n{json.dumps(topics, ensure_ascii=False)}"
            )

            for attempt in range(3):
                response = openai.ChatCompletion.create(
                    model="gpt-6.2-sol",
                    messages=[
                        {"role": "system", "content": "You generate concise, distinct topic labels."},
                        {"role": "user", "content": prompt}
                    ],
                    max_completion_tokens=max(100, len(topics) * 30),
                    stop=None,
                    temperature=1
                )
                content = response.choices[0].message["content"]
                if not content:
                    raise ValueError("The model returned an empty response.")

                generated = json.loads(content)
                if not isinstance(generated, list):
                    raise ValueError("The model response must be a JSON array.")

                labels_by_topic_id = {}
                seen_topic_ids = set()
                for item in generated:
                    if not isinstance(item, dict):
                        raise ValueError("Each model response item must be a JSON object.")
                    topic_id = item.get("topic_id")
                    label = item.get("label")
                    if (
                        isinstance(topic_id, bool)
                        or not isinstance(topic_id, int)
                        or topic_id not in topic_ids
                    ):
                        raise ValueError(f"Invalid topic_id in model response: {topic_id!r}")
                    if topic_id in seen_topic_ids:
                        raise ValueError(f"Repeated topic_id in model response: {topic_id}")
                    if not isinstance(label, str) or not label.strip():
                        raise ValueError(f"Missing or invalid label for topic_id {topic_id}.")

                    labels_by_topic_id[topic_id] = " ".join(label.split())
                    seen_topic_ids.add(topic_id)

                if seen_topic_ids != set(topic_ids):
                    raise ValueError("The model response did not include every topic_id exactly once.")

                labels = [labels_by_topic_id[topic_id] for topic_id in topic_ids]

                labels_by_key = {}
                for topic_id, label in zip(topic_ids, labels):
                    key = " ".join(label.split()).casefold()
                    labels_by_key.setdefault(key, []).append(topic_id)
                duplicates = {
                    label: duplicate_topic_ids
                    for label, duplicate_topic_ids in labels_by_key.items()
                    if len(duplicate_topic_ids) > 1
                }
                if not duplicates:
                    self.df["Label_update"] = labels
                    logger.info("Unique labels generated for all topics.")
                    return

                duplicate_details = "; ".join(
                    f"{label!r} for topic IDs {duplicate_topic_ids}"
                    for label, duplicate_topic_ids in duplicates.items()
                )
                logger.warning(
                    "Model returned duplicate labels on attempt %s: %s",
                    attempt + 1,
                    duplicate_details
                )
                prompt = (
                    "The previous response contained duplicate labels: "
                    f"{duplicate_details}. Generate the complete JSON array again, "
                    "ensuring every label is unique. Preserve valid labels where "
                    "possible, but change duplicates.\n\n"
                    f"Topics:\n{json.dumps(topics, ensure_ascii=False)}"
                )

            raise ValueError(
                "The model returned duplicate labels after 3 attempts; no labels were saved."
            )
        except Exception as e:
            logger.error("Failed to generate labels: %s", e)
            raise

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
    data_path = "../../job_outputs/merged_model_0.99/topic_info_first_manual_clean.csv"
    output_path = "../../job_outputs/merged_model_0.99/labeled_topic_info_v3.csv"
    openai_api_key = os.getenv("OPENAI_API_KEY")

    labeler = topicLabeler(data_path, output_path, openai_api_key)
    labeler.load_data()
    labeler.generate_labels()
    labeler.save_results()
