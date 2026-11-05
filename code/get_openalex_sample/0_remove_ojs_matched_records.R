library(tidyverse)
library(readr)

combined_oa_ojs_ids <- read_csv("data/ojs_feb2026/combined_oa_ojs_ids.csv")

openalex_ids <- combined_oa_ojs_ids %>% select(openalex_id) %>% unique()

openalex_ids%>% 
  write_csv("data/ojs_feb2026/oa_ojs_ids.csv")
