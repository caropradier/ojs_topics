library(tidyverse)
library(arrow)
library(readr)

OJS_field_2026_final <- read_delim("data/ojs_jun26/OJS_field_2026_final.txt",
                                 delim = "\t", escape_double = FALSE, escape_backslash = TRUE,
                                 trim_ws = TRUE, quote = "\"", na = c('\\N',"\"\"" ))


meta_ojs_june <- OJS_field_2026_final %>% 
  select(id,doi,publish_date,finalField,country_consolidated) 

meta_ojs_june <- meta_ojs_june %>% 
  mutate(finalField = ifelse(finalField == "", NA, finalField)) %>% 
  mutate(country_consolidated = ifelse(country_consolidated == "", NA, country_consolidated))

write_parquet(meta_ojs_june, "data/ojs_jun26/meta_ojs_june.parquet")

meta_ojs_june %>% 
  group_by(finalField) %>% 
  summarise(n = n_distinct(id)) %>% 
  ungroup() %>% 
  mutate(p = n/sum(n)) %>% 
  ggplot(aes(x = reorder(finalField,p),y = p))+
  geom_col()+
  coord_flip()+
  theme_minimal()


meta_ojs_june %>% 
  group_by(country_consolidated) %>% 
  summarise(n = n_distinct(id)) %>% 
  ungroup() %>% 
  mutate(p = n/sum(n)) %>% 
  ggplot(aes(x = reorder(country_consolidated,p),y = p))+
  geom_col()+
  coord_flip()+
  theme_minimal()

###journal metadata
meta_journals <- OJS_field_2026_final %>% 
  select(id,context_id,publish_date,issns,country_consolidated,context_name) %>% 
  mutate(Pub_ID = paste0("ojs-",id)) %>% 
  mutate(publish_date = as.integer(substr(publish_date,1,4))) 

write_parquet(meta_journals, "data/ojs_jun26/journals_meta_ojs_june.parquet")
