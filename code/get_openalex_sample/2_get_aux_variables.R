library(tidyverse)
library(arrow)
library(readr)
library(readxl)
library(stringr)

source("code/utils.R")

#####fields######


oa_field <- load_parquet_shards(
  name_part = "oa_ojs_sample_ref_filter_fields",
  dir_path = "data/openalex_sample/reference_filter_processed/field"
) %>% unique()

oa_field <- oa_field %>% 
  mutate(Pub_ID = paste0("oa", "-", work_id)) %>% 
  select(-work_id)

combined_oa_ojs_ids <- read_csv("data/ojs_feb2026/combined_oa_ojs_ids.csv")

ojs_field <- read_parquet("data/ojs_jun26/meta_ojs_june.parquet") %>% 
  select(id, "field" = "finalField")%>% unique()

ojs_field <- ojs_field %>% 
  mutate(Pub_ID = paste0("ojs", "-", id)) %>% 
  select(-id)


all_field_info <- bind_rows(oa_field,ojs_field)

all_field_info <- all_field_info %>% unique()

n_distinct(all_field_info$Pub_ID)

all_field_info <- all_field_info %>% 
  distinct(Pub_ID, .keep_all = T)

write_parquet(all_field_info, "data/openalex_sample/reference_filter_processed/fields_ojs_oa.parquet")

#####country of publication - comparing to the sample###########

# oa_issns <- load_parquet_shards(
#   name_part = "oa_ojs_sample_ref_filter_issns",
#   dir_path = "data/openalex_sample/reference_filter_processed/issns"
# )



# oa_country_pub <- oa_issns %>% 
#   select(-issn)  %>% unique()

#n_distinct(oa_country_pub$work_id)

write_parquet(oa_country_pub,"data/openalex_sample/reference_filter_processed/issns/clean_country.parquet")

oa_country_pub <- read_parquet("data/openalex_sample/reference_filter_processed/issns/clean_country.parquet")

# oa_country_pub %>% 
#   group_by(country_code) %>% 
#   summarise(n = n_distinct(work_id)) %>% 
#   ungroup() %>% 
#   slice_max(n=30,order_by = n) %>% 
#   ggplot(aes(x = country_code,y=n))+
#   geom_col()+
#   coord_flip()

meta_ojs <- read_parquet("data/ojs_jun26/meta_ojs_june.parquet")

# meta_ojs %>%
#   group_by(country_consolidated) %>%
#   summarise(n = n_distinct(id)) %>%
#   ungroup() %>%
#   slice_max(n=30,order_by = n) %>%
#   ggplot(aes(x = country_consolidated,y=n))+
#   geom_col()+
#   coord_flip()

ojs_country_pub <- meta_ojs %>% 
  select(id,country_consolidated) %>% 
  mutate(country_consolidated =ifelse(( country_consolidated == ""), NA, country_consolidated)) %>% 
  unique()


oa_country_pub <- oa_country_pub %>% 
  mutate(Pub_ID = paste0("oa", "-", work_id)) %>% 
  select(-work_id)

ojs_country_pub <- ojs_country_pub %>% 
  mutate(Pub_ID = paste0("ojs", "-", id)) %>% 
  select(-id,"country_code" = "country_consolidated")

pub_country <- bind_rows(oa_country_pub,ojs_country_pub) %>% unique()

write_parquet(pub_country, "data/openalex_sample/reference_filter_processed/country_pub_ojs_oa.parquet")


#####country of publication - comparing to all eligible articles###########

oa_issns <- load_parquet_shards(
  name_part = "oa_ref_filter_country_issns",
  dir_path = "data/oa_country_all_eligible"
)

oa_country_pub <- oa_issns %>%
  select(-issn)  

#rm(oa_issns)

oa_country_pub <- oa_country_pub %>% 
  filter(!is.na(country_code))

n_distinct(oa_country_pub$work_id)

oa_country_pub <- oa_country_pub %>% 
  distinct(work_id,.keep_all = T)

write_parquet(oa_country_pub,"data/oa_country_all_eligible/clean_country.parquet")

oa_country_pub <- read_parquet("data/oa_country_all_eligible/clean_country.parquet")

# oa_country_pub %>%
#   group_by(country_code) %>%
#   summarise(n = n_distinct(work_id)) %>%
#   ungroup() %>%
#   slice_max(n=30,order_by = n) %>%
#   ggplot(aes(x = country_code,y=n))+
#   geom_col()+
#   coord_flip()

meta_ojs <- read_parquet("data/ojs_jun26/meta_ojs_june.parquet")

# meta_ojs %>%
#   group_by(country_consolidated) %>%
#   summarise(n = n_distinct(id)) %>%
#   ungroup() %>%
#   slice_max(n=30,order_by = n) %>%
#   ggplot(aes(x = country_consolidated,y=n))+
#   geom_col()+
#   coord_flip()

ojs_country_pub <- meta_ojs %>% 
  select(id,country_consolidated) %>% 
  mutate(country_consolidated =ifelse((country_consolidated == ""), NA, country_consolidated)) %>% 
  unique()


oa_country_pub <- oa_country_pub %>% 
  mutate(Pub_ID = paste0("oa", "-", work_id)) %>% 
  select(-work_id)

ojs_country_pub <- ojs_country_pub %>% 
  mutate(Pub_ID = paste0("ojs", "-", id)) %>% 
  select(-id,"country_code" = "country_consolidated")

pub_country <- bind_rows(oa_country_pub,ojs_country_pub) 
rm(oa_country_pub,ojs_country_pub) 

pub_country <- pub_country %>% 
mutate(origin = ifelse(grepl("oa-",Pub_ID), "openalex", "ojs"))

pub_country <- pub_country %>% 
  mutate(country_code = case_when(country_code == "AJ" ~ "AZ",
                                  country_code == "BU" ~ "BG",
                                  country_code == "CAU" ~ "US",
                                  country_code == "DCU" ~ "US",
                                  country_code == "MIU" ~ "US",
                                  country_code == "NHU" ~ "US",
                                  country_code == "NVU" ~ "US",
                                  country_code == "NYU" ~ "US",
                                  country_code == "OHU" ~ "US",
                                  country_code == "ORU" ~ "US",
                                  country_code == "ONC" ~ "CA",
                                  country_code == "CB" ~ "KH",
                                  country_code == "ENK" ~ "GB",
                                  country_code == "KO" ~ "KR",
                                  country_code == "KU" ~ "KW",
                                  country_code == "PO" ~ "PT",
                                  country_code == "QUC" ~ "CA",
                                  country_code == "RM" ~ "MH",
                                  country_code == "SP" ~ "ES",
                                  country_code == "TS" ~ "TN",
                                  country_code == "TU" ~ "TR",
                                  country_code == "TXU" ~ "US",
                                  country_code == "VAU" ~ "US",
                                  country_code == "VM" ~ "VN",
                                  TRUE ~ country_code))


write_parquet(pub_country, "data/oa_country_all_eligible/country_pub_ojs_oa.parquet")
