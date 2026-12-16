library(tidyverse)
library(arrow)
library(readr)
library(readxl)
source("code/utils.R")

###first labeling and manual validation######

outlier_topics <- c(-1,391,1025,2412,1329,866,246,1229,462,508,604,
                    305,552,803,865,1025,1098,1169,1229,1343,1447,
                    1487,1534,1582,1880,2179,2384,2720,103,283,
                    353,817,1695,1835,2283,130,788,528,340,1322,831,
                    711,1020,947,2607,432,1135,150,296,483,1188,1353,
                    280,1021,94,198,456,688,696,822,955,1285,1633,1806,1884,2096,2327,
                    129,1019,779,1128,1364,661,2109,137,
                    449,1390,1683,258,295,1242,1452,651,680,
                    1043,747,952,1535,507,350,1567,657,845,1986,
                    2059,2592,65,2524,1933,2745,1262,1632,1525,1476,
                    1911,2204,800,1038,1436,1577,873,
                    562,601,1057,279,2332,1231,1713,2670,597,706,639)

# example_outliers <- read_csv("job_outputs/merged_model_0.99/unique_labeled_topic_info.csv")%>% janitor::clean_names()%>% 
#   filter(topic %in%outlier_topics)
# v <- doc_topic %>% filter(Topic == 462)

topic_info_u <- read_csv("job_outputs/merged_model_0.99/unique_labeled_topic_info.csv") %>% janitor::clean_names()  %>% 
  filter(!topic %in%outlier_topics)
topic_info_t <- read_csv("job_outputs/merged_model_0.99/labeled_topic_info.csv") %>% janitor::clean_names()  %>% 
  filter(!topic %in%outlier_topics)

topic_info_u <- topic_info_u %>% 
  filter(!grepl("General topic", label, ignore.case = TRUE))

topic_info <- topic_info_t %>% 
  filter(!topic %in% topic_info_u$topic) %>% 
  bind_rows(topic_info_u)

reps <- topic_info %>%
  group_by(label) %>% 
  filter(n() > 1) %>% 
  ungroup() %>% 
  arrange(label) %>% 
  filter(!topic %in%c(837,686))


#I think they should just be merged, they are truly similar
eqs <- reps %>% 
  group_by(label) %>% 
  mutate(first = min(topic)) %>% 
  ungroup() %>% 
  select(topic,first)

#eqs with different name
eqs2 <- data.frame(
  "topic" = c(320,373,611,1743 #medieval literature
              ,504,566 #medieval society
              ,877,1063 #credit
              ,881,896,939,1035,665#loan
              ,837,974,1031,1062,686#price index
              ,982,1051,914#cafe
              ,672,858,878,953,958#external resolutions
              ,1888,1440#supreme court
              ,304,388#iot sensor
              ,1783,1913,1921,1983#health care
  ),
  "first" = c(320,320,320,320
              ,504,504
              ,877,877
              ,665,665,665,665,665
              ,686,686,686,686,686
              ,914,914,914
              ,672,672,672,672,672
              ,1440,1440
              ,304,304
              ,1783,1783,1783,1783
              
  )
)

eqs <- bind_rows(eqs,
                 eqs2)



agg_info <- reps %>% 
  group_by(label) %>% 
  mutate(first = min(topic)) %>% 
  ungroup() %>% 
  mutate(topic = first) %>% 
  group_by(topic) %>% 
  mutate(count = sum(count)) %>% 
  distinct(topic, .keep_all = T) %>% 
  select(-first)

agg_info2 <- topic_info %>% 
  filter(topic%in%eqs2$topic) %>% 
  left_join(eqs2,by = "topic") %>% 
  mutate(topic = first) %>% 
  group_by(topic) %>% 
  mutate(count = sum(count)) %>% 
  distinct(topic, .keep_all = T) %>% 
  select(-first)



topic_info <- topic_info %>% 
  filter(!topic %in% eqs$topic) %>% 
  bind_rows(agg_info,agg_info2)

topic_info <- topic_info %>% 
  mutate(label = ifelse(topic == 1783, "Healthcare",label))

rm(topic_info_t, topic_info_u,reps)


coordinates <- read_csv("job_outputs/merged_model_0.99/topic_coordinates_tsne.csv")
coordinates$topic <- seq.int(nrow(coordinates)) -2
coordinates <- coordinates %>%  filter(!topic %in%outlier_topics)

#averge for the merged topics
avgs <- coordinates %>% 
  left_join(eqs, by = "topic") %>% 
  filter(!is.na(first)) %>% 
  group_by(first) %>% 
  summarise(x = mean(x), y = mean(y)) %>% 
  ungroup() %>% 
  rename("topic" = "first")

coordinates <- coordinates %>% 
  filter(!topic %in% eqs$topic) %>% 
  bind_rows(avgs)

rm(avgs)

doc_topic <-  read_parquet("job_outputs/merged_model_0.99/complete_merged_document_topics.parquet")

doc_topic <- doc_topic %>% 
  filter(!Topic %in%outlier_topics)%>% 
  left_join(eqs, by = c("Topic"="topic")) %>% 
  mutate(Topic = ifelse(is.na(first), Topic, first)) %>% 
  select(-first)

write_parquet(doc_topic,"job_outputs/merged_model_0.99/document_topics_first_manual_clean.parquet")
write_parquet(coordinates,"job_outputs/merged_model_0.99/coordinates_tsne_first_manual_clean.parquet")
write_csv(topic_info,"job_outputs/merged_model_0.99/topic_info_first_manual_clean.csv")

#####verify labels with updated model#####

old_topic_info<-  read_csv("job_outputs/merged_model_0.99/topic_info_first_manual_clean.csv") %>% janitor::clean_names()
topic_info <-  read_csv("job_outputs/merged_model_0.99/labeled_topic_info_v2.csv") %>% janitor::clean_names()

topic_info <- topic_info %>% 
  mutate(label_update = ifelse(is.na(label_update),label,label_update))

write_csv(topic_info,"job_outputs/merged_model_0.99/labeled_topic_info_v2.csv")

reps <- topic_info %>% group_by(label_update) %>% filter(n()>1)

topic_info <- topic_info %>% 
  mutate(label_update = ifelse(topic %in% reps$topic, label,label_update))

reps <- topic_info %>% group_by(label_update) %>% filter(n()>1)

#####verify unique labels with updated model#####

topic_info <-  read_csv("job_outputs/merged_model_0.99/labeled_topic_info_v3.csv") %>% janitor::clean_names()

topic_info <- topic_info %>% 
  mutate(label_update = case_when(topic == 320 ~ "Medieval England Literature",
                   TRUE ~label_update))

topic_info %>% 
  group_by(label_update) %>% 
  filter(n() >1)

write_csv(topic_info,"job_outputs/merged_model_0.99/labeled_topic_info_v3_correction.csv")
