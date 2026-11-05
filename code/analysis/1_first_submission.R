library(tidyverse)
library(arrow)
library(readr)
library(readxl)
library(countrycode)
library(ggrepel)
library(sf)
library(rmapshaper)
library(wesanderson)
library(leaflet)
library(patchwork)
library(viridis)
library(ggridges)
source("code/utils.R")

###load######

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

##load
doc_topic <-  read_parquet("job_outputs/merged_model_0.99/complete_merged_document_topics.parquet")

doc_topic <- doc_topic %>% 
  filter(!Topic %in%outlier_topics)%>% 
  left_join(eqs, by = c("Topic"="topic")) %>% 
  mutate(Topic = ifelse(is.na(first), Topic, first)) %>% 
  select(-first)

#####filter out journals with insufficient publications#####

meta_journals <- read_parquet("data/ojs_jun26/journals_meta_ojs_june.parquet") 

exclusion_journals <- meta_journals %>% 
  inner_join(doc_topic, by = "Pub_ID")%>% 
  rename("publication_year"="publish_date") %>% 
  filter(publication_year >=2000) %>% 
  filter(publication_year <2025) 

n_year <- exclusion_journals %>% 
  group_by(context_id) %>% 
  summarise(n_papers = n_distinct(id),
            n_active_years = n_distinct(publication_year)) %>% 
  ungroup() %>% 
  mutate(papers_per_year = n_papers/n_active_years)

keep <- n_year %>% 
  filter(papers_per_year >=5)

meta_journals %>% 
  filter(!context_id %in% keep$context_id) %>% 
  summarise(n = n_distinct(context_id))

#loss = 1599 journals (prop = 0.02897369)

remove_articles <- meta_journals %>% 
  filter(!context_id %in% keep$context_id)

doc_topic %>% 
  group_by(origin) %>% 
  summarise(n = n_distinct(Pub_ID))

# origin          n
# <chr>       <int>
#   1 ojs      14170829
# 2 openalex 17357675

doc_topic %>% 
  filter(!Pub_ID %in% remove_articles$Pub_ID) %>% 
  group_by(origin) %>% 
  summarise(n = n_distinct(Pub_ID))

# origin          n
# <chr>       <int>
#   1 ojs      14131925
# 2 openalex 17357675

#loss =  38904 articles (prop = 0.001233931)

doc_topic <- doc_topic %>% 
  filter(!Pub_ID %in% remove_articles$Pub_ID)

######journal description ###############

meta_ojs_raw <- read_parquet("data/ojs_jun26/meta_ojs_june.parquet") %>% 
  mutate(Pub_ID = paste0("ojs-",id))

meta_ojs <- meta_ojs_raw %>% 
  mutate(publish_date = as.integer(substr(publish_date,1,4))) 
rm(meta_ojs_raw)

meta_ojs <- meta_ojs %>% 
  filter(!Pub_ID %in% remove_articles$Pub_ID)

desc_data <- doc_topic %>% 
  inner_join(meta_ojs %>% 
               select(Pub_ID,publish_date,finalField) %>% filter(!is.na(publish_date)), by = "Pub_ID") 

meta_journals <- read_parquet("data/ojs_jun26/journals_meta_ojs_june.parquet")

desc_journal_data <- meta_journals %>% 
  filter(!is.na(publish_date)) %>% 
  inner_join(doc_topic, by = "Pub_ID")%>% 
  rename("publication_year"="publish_date") %>% 
  filter(publication_year >=2000) %>% 
  filter(publication_year <2025) 

all_descriptive <- desc_journal_data %>% 
  left_join(desc_data %>% select(Pub_ID,finalField), by = "Pub_ID")

desc_journal_data %>%
  summarise(n = n_distinct(context_id))
#53589

desc_journal_data %>%
  group_by(context_id) %>% 
  summarise(n = n_distinct(id)) %>% 
  ungroup() %>% 
  summarise("max" = max(n),
            "median" = median(n),
            "mean" = mean(n),
            "min" = min(n))



n_journals_time <- desc_journal_data %>% 
  group_by(publication_year) %>% 
  summarise(n = n_distinct(context_id)) %>% 
  filter(publication_year < 2025) %>% 
  ggplot(aes(x = publication_year, y = n))+
  geom_line()+
  theme_minimal()+
  labs(x = "Publication year",
       y = "n Journals"
       ,title = "A"
  )

evol_median_mean <- desc_journal_data %>% 
  group_by(context_id,publication_year) %>% 
  summarise(n = n_distinct(id)) %>% 
  group_by(publication_year) %>% 
  summarise("Mean" = mean(n),
            "Median" = median(n)) %>% 
  ungroup() %>% 
  pivot_longer(cols = c("Mean","Median"), names_to = "ind", values_to = "value") 

evol_size <- evol_median_mean%>% 
  filter(publication_year < 2025) %>% 
  ggplot(aes(x = publication_year, y = value,
             group = ind, color = ind,fill = ind))+
  geom_point()+
  geom_smooth(size = .2)+
  theme_minimal()+
  theme(legend.position = c(.8,.5))+
  scale_color_brewer(palette = "Accent")+
  scale_fill_brewer(palette = "Accent")+
  labs(color = "", fill="",
       x = "Publication year",
       y = "Mean / Median number of articles"
       ,title = "B"
  )



main_disc_journal <- all_descriptive %>% 
  filter(publication_year < 2025) %>% 
  group_by(context_id,domainid) %>% 
  summarise(n = n_distinct(id)) %>% 
  ungroup() %>% 
  mutate(finalDomain = case_when(domainid == 0 ~ "Unknown",
                                 domainid == 1 ~ "Life Sciences",
                                 domainid == 2 ~ "Social Sciences",
                                 domainid == 3 ~ "Physical Sciences" ,
                                 domainid == 4 ~ "Health Sciences" )) %>% 
  filter(finalDomain !=  "Unknown") %>% 
  group_by(context_id) %>% 
  mutate(p = n/sum(n)) %>% 
  group_by(context_id) %>% 
  slice_max(order_by = p, n = 1) %>% 
  ungroup() %>% 
  mutate(main = ifelse(p>=.5,finalDomain,"Multidisciplinary")) %>% 
  select(main,context_id) %>% 
  unique()

#table(main_disc_journal$main)



dom_dist <-  all_descriptive %>% 
  filter(publication_year < 2025) %>%
  inner_join(main_disc_journal, by = "context_id") %>% 
  group_by(context_id,main) %>% 
  summarise(n = n_distinct(id))  

boxplot_discipline <- dom_dist %>% 
  ggplot(aes(y = log(n), x = main, fill = main))+
  geom_boxplot()+
  scale_fill_brewer(palette = "Oranges")+
  theme_minimal()+
  coord_flip()+
  theme(legend.position = "none")+
  scale_y_continuous(labels = function(x) paste0(round(exp(x),1)))+
  labs(color = "", fill="",
       x = "Domain",
       y = "n Articles (log scale)"
       ,title = "C"
  )



top <- n_journals_time +evol_size +boxplot_discipline


top_countries <- all_descriptive %>% 
  filter(country_consolidated!="") %>% 
  group_by(country_consolidated) %>% 
  summarise(n = n_distinct(context_id)) %>% 
  ungroup() %>% 
  slice_max(n = 10, order_by = n) %>% 
  arrange(-n) %>% 
  mutate(name = countrycode(country_consolidated, 'iso2c', 'country.name'))

order_countries <- top_countries %>%  pull(name)

top_countries <- top_countries %>%   pull(country_consolidated)

country_freq <- all_descriptive %>% 
  filter(publication_year < 2025) %>% 
  mutate(country_consolidated = ifelse(country_consolidated%in%top_countries,
                                       countrycode(country_consolidated, 'iso2c', 'country.name'),
                                       "Other")) %>% 
  group_by(country_consolidated) %>% 
  summarise(n = n_distinct(context_id)) %>% 
  mutate(country_consolidated = factor(country_consolidated,
                                       levels = rev(c(order_countries,"Other"))
  )) %>% 
  mutate(p = n/sum(n))

country_freq_plot <- country_freq%>% 
  ggplot(aes(x = country_consolidated, y = n))+
  geom_col(fill = "#FFD700",alpha = .7)+
  geom_text(aes(label = paste0(round(p*100,1), "%")
                #,hjust = -1
                ,hjust = ifelse(country_consolidated %in% c("Indonesia", "Brazil", "Other"), 1.5,-.5)
  ),
  size =3)+
  theme_minimal()+
  coord_flip() +
  labs(y = "n Journals",x = "Country"
       ,title = "D"
  )

country_freq_plot


n_country <- all_descriptive %>% 
  filter(publication_year < 2025) %>% 
  mutate(country_consolidated = ifelse(country_consolidated%in%top_countries,
                                       countrycode(country_consolidated, 'iso2c', 'country.name'),
                                       "Other")) %>% 
  group_by(context_id,country_consolidated) %>% 
  summarise(n = n_distinct(id))



country_boxplot <- n_country %>% 
  mutate(country_consolidated = factor(country_consolidated,
                                       levels = rev(c(order_countries,"Other"))
  )) %>% 
  ggplot(aes(x = log(n), y = country_consolidated))+
  geom_boxplot(fill = "#FFD700",alpha = .7)+
  theme_minimal()+
  scale_x_continuous(labels = function(x) paste0(round(exp(x),1)))+
  labs(color = "", fill="",
       y = "Country",
       x = "n Articles (log scale)"
       ,title = "E"
  )


bottom <- country_freq_plot + country_boxplot

top/bottom 

ggsave("results/first_submission/fig1.png",bg = "white", 
       width = 12, height = 8)

#######discipline and language composition#####

field_comp <- desc_data %>% 
  filter(!is.na(finalField)) %>% 
  group_by(finalField) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  mutate(p = n/sum(n))

top_field <- field_comp %>% 
  filter(p > 0.005) %>% pull(finalField)

oa_field <- load_parquet_shards(
  name_part = "oa_ref_filter_field_comp",
  dir_path = "data/oa_desc_all_eligible"
)

oa_field <- oa_field %>% 
  filter(publication_year >=2000) %>% 
  filter(publication_year <2025) %>% 
  filter(field != "No data") %>% 
  group_by(field) %>% 
  summarise(n = sum(work_id)) %>% 
  ungroup() %>% 
  mutate(p_oa = n/sum(n))


ojs_field <-desc_data %>% 
  filter(publish_date >=2000) %>% 
  filter(publish_date <2025) %>% 
  filter(!is.na(finalField)) %>% 
  group_by(finalField) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  ungroup() %>% 
  mutate(p_ojs = n/sum(n))


compare_field <- oa_field %>% 
  left_join(ojs_field, by =c("field" = "finalField")) %>% 
  mutate(diff =log(p_ojs/p_oa)) %>% 
  ggplot(aes(x = log(p_ojs), 
             y = log(p_oa), 
             color = diff,
             size = p_ojs))+
  geom_point(alpha = .5)+
  geom_text_repel(aes(label = str_wrap(field,20)),
                  size = 3,
                  fontface = 'bold',
                  max.overlaps = 30,
                  seed = 1234)+
  scale_y_continuous(labels = function(x) paste0(round(exp(x)*100,1),"%"))+
  scale_x_continuous(labels = function(x) paste0(round(exp(x)*100,1),"%"))+
  scale_size_continuous(range = c(1,8))+
  theme_minimal()+
  theme(legend.position = "top")+
  theme(legend.key.width = unit(1, "cm"))+
  scale_color_gradient2(
    low = "#36A5AA",
    mid = "#D9CB80",
    high = "#F5191C",
    midpoint = 0)+
  labs(x = "% Publications in OJS (log scale)", 
       y = "% Publications in OA (log scale)",
       size = "% Publications\nin OJS",
       color = "Log-ratio between\nOJS and OpenAlex",
       title = "A")

compare_field


##language

lang_comp <- desc_data %>% 
  group_by(language) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  mutate(p = n/sum(n))

top_lang <- lang_comp %>% 
  filter(p > 0.01) %>% pull(language)

ojs_language <- desc_data %>% 
  filter(publish_date >=2000) %>% 
  filter(publish_date <2025) %>% 
  mutate(language = ifelse(language %in% top_lang, language, "other")) %>% 
  group_by(language) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  ungroup() %>% 
  mutate(p_ojs = n/sum(n))


oa_language <- load_parquet_shards(
  name_part = "oa_ref_filter_lang_comp",
  dir_path = "data/oa_desc_all_eligible"
)

oa_language <- oa_language%>% 
  filter(publication_year >=2000) %>% 
  filter(publication_year <2025) %>% 
  mutate(language = ifelse(language %in% top_lang, language, "other")) %>% 
  group_by(language) %>% 
  summarise(n = sum(work_id)) %>% 
  ungroup() %>% 
  mutate(p_oa = n/sum(n))

lang_plot <- oa_language %>% 
  left_join(ojs_language, by =c("language")) %>% 
  rename("OpenAlex"="p_oa",
         "OJS" = "p_ojs") %>% 
  pivot_longer(c("OpenAlex", "OJS"), names_to = "source", values_to = "value") %>% 
  mutate(language = case_when(language == "en" ~ "English",
                              language == "id" ~ "Indonesian",
                              language == "pt" ~ "Portuguese",
                              language == "es" ~ "Spanish",
                              language == "de" ~ "German",
                              language == "ar" ~ "Arabic",
                              language == "ru" ~ "Russian",
                              language == "other" ~ "Other")) %>% 
  mutate(language = factor(language, 
                           levels = rev(c("English","Indonesian","Portuguese","Spanish","German","Arabic","Russian","Other")))) %>% 
  ggplot(aes(x =language, y = value, fill = source))+
  geom_col(position = "dodge")+
  coord_flip()+
  scale_y_continuous(labels = function(x) paste0(x*100,"%"))+
  scale_x_discrete(labels = function(x) str_wrap(x,25))+
  theme_minimal()+
  scale_fill_manual(values = c("#E78300","#68B699"))+
  theme(legend.position = "top")+
  theme(panel.grid.minor = element_blank())+
  labs(x = "", y = "% Publications", fill = "",
       title = "B")


compare_field +lang_plot + plot_layout(widths = c(.8,.2))

ggsave("results/first_submission/fig2.png",bg = "white", 
       width = 12, height = 8)


#####maps#####

doc_country <- read_parquet("data/oa_country_all_eligible/country_pub_ojs_oa.parquet") %>%
  filter(!Pub_ID %in% remove_articles$Pub_ID) 

#only open alex
country_comp_oa <- doc_country %>% 
  filter(origin == "openalex") %>% 
  group_by(country_code) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  ungroup() %>% 
  mutate(p_oa = n/sum(n))


#only ojs
country_comp_ojs <- doc_country %>% 
  filter(origin == "ojs") %>% 
  group_by(country_code) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  ungroup() %>% 
  mutate(p_ojs = n/sum(n))


#oa and ojs
country_comp_all <- doc_country %>% 
  group_by(country_code) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  ungroup() %>% 
  mutate(p_all = n/sum(n))

compare <- country_comp_all %>% 
  filter(n >30) %>% 
  left_join(country_comp_oa %>% 
              select(-n),
            by = "country_code") %>% 
  mutate(gain = (p_all - p_oa)/p_oa) 


#read
res <- compare %>%
  mutate(name = countrycode(country_code,'iso2c', 'country.name')) %>% 
  arrange(-p_all,-gain)

aux_map <- ggplot2::map_data('world') %>%
  select(region,subregion) %>%
  unique()

map <- ggplot2::map_data('world')%>%
  filter(region != "Antarctica") %>%
  mutate(iso2c = countrycode(region, 'country.name', 'iso2c')) %>%
  mutate(iso2c = case_when(region == "Kosovo" ~"XK",
                           region == "Micronesia" ~"FM",
                           region == "Western Sahara" ~ "MA",
                           region == "Virgin Islands" ~ "VG",
                           subregion == "Hong Kong" ~ "HK",
                           subregion == "Macao" ~ "MO",
                           iso2c == "CW"|iso2c == "AW" ~"ABC",
                           TRUE ~ iso2c))

fill_limits <- quantile(compare$gain, c(0.0, 0.8), na.rm = TRUE)
max_abs <- max(abs(fill_limits))
min_abs <- min(abs(fill_limits))


get_discrete_colors <- colorRampPalette(c("#022E73", "#F7F7F7",  "#781806"))
discrete_palette <- get_discrete_colors(25)



pct <- function(x) paste0(round(100 * x), "%")

breaks <- c(
  -min_abs, -0.60 * min_abs, -0.35 * min_abs,
  0,
  0.1 * max_abs, 0.35 * max_abs, 
  0.60 * max_abs, max_abs, max(compare$gain, na.rm = TRUE)
)

breaks <- sort(unique(breaks))

labels <- c()
for (i in seq(length(breaks)-1)) {
  labels[i] <- paste0(pct(breaks[i]), " : ", pct(breaks[i+1]))
}


labels[length(labels)] <- paste0(pct(breaks[length(labels)]), " +")



map %>% 
  left_join(compare , 
            by = c("iso2c" = "country_code")) %>% 
  mutate(p_bin = cut(gain, breaks = breaks, 
                     labels = labels, 
                     include.lowest = TRUE)) %>%
  mutate(p_bin = forcats::fct_na_value_to_level(p_bin, level = "No data")) %>% 
  ggplot(aes(x = long, y = lat, group = group, fill = p_bin)) +
  geom_polygon(color = "black", size = .2) +
  scale_fill_manual(values = c(discrete_palette[c(3,5,9,16,19,21,23,25)],
                               #,na.value = 
                               "#EEE9E9")
  )+
  theme_void() +
  labs(title = "",
       fill = "% Gain or loss\n in participation",
       y = "", x = "") +
  coord_fixed(1.3) +
  scale_x_continuous(expand = c(0, 0)) +
  scale_y_continuous(expand = c(0, 0)) +
  theme(legend.position = "bottom")+
  guides(fill = guide_legend(nrow = 1, keywidth = 4, keyheight = .7, label.position = "bottom"))
#theme(legend.key.width = unit(2, "cm"))

ggsave("results/first_submission/fig3.png",bg = "white", 
       width = 12, height = 8)

####for reference, only ojs and only openalex

##oa
map %>% 
  left_join(country_comp_oa , 
            by = c("iso2c" = "country_code")) %>% 
  ggplot(aes(x = long, y = lat, group = group, fill = p_oa)) +
  geom_polygon(color = "black", size = .2) +
  theme_void() +
  scale_fill_viridis_c(breaks = scales::breaks_pretty(n = 15),
                       begin = .2,
                       labels = function(x) paste0(round(x*100,1),"%"))+
  labs(title = "",
       fill = "% Publications\nin OpenAlex\n(excluding OJS)",
       y = "", x = "") +
  coord_fixed(1.3) +
  scale_x_continuous(expand = c(0, 0)) +
  scale_y_continuous(expand = c(0, 0)) +
  theme(legend.position = "bottom")+
  theme(
    legend.key.width = unit(2.5, "cm") 
  )

ggsave("results/first_submission/sup2.png",bg = "white", 
       width = 12, height = 8)


##ojs
map %>% 
  left_join(country_comp_ojs , 
            by = c("iso2c" = "country_code")) %>% 
  ggplot(aes(x = long, y = lat, group = group, fill = p_ojs)) +
  geom_polygon(color = "black", size = .2) +
  theme_void() +
  scale_fill_viridis_c(breaks = scales::breaks_pretty(n = 15),
                       begin = .2,
                       labels = function(x) paste0(round(x*100,1),"%"))+
  labs(title = "",
       fill = "% Publications\nin OJS",
       y = "", x = "") +
  coord_fixed(1.3) +
  scale_x_continuous(expand = c(0, 0)) +
  scale_y_continuous(expand = c(0, 0)) +
  theme(legend.position = "bottom")+
  theme(
    legend.key.width = unit(2.5, "cm") 
  )

ggsave("results/first_submission/sup1.png",bg = "white", 
       width = 12, height = 8)

#topic space-----------------####

########-discipline########

dom_freqs <- bind_rows(
  
  doc_topic %>% 
    #use information on known domains
    filter(domainid != 0) %>% 
    group_by(Topic,domainid) %>% 
    summarise(n = n_distinct(Pub_ID)) %>% 
    group_by(Topic) %>% 
    mutate(p =n/sum(n)) %>% 
    group_by(Topic) %>% 
    slice_max(n =1,order_by = p) %>% 
    ungroup() %>% 
    mutate(finalDomain = case_when(#domainid == 0 ~ "Unknown",
      domainid == 1 ~ "Life Sciences",
      domainid == 2 ~ "Social Sciences",
      domainid == 3 ~ "Physical Sciences" ,
      domainid == 4 ~ "Health Sciences" )) %>% 
    mutate(finalDomain = ifelse(p<.5,"Multidisciplinary",finalDomain )) 
  ,
  doc_topic %>% 
    group_by(Topic,domainid) %>% 
    summarise(n = n_distinct(Pub_ID)) %>% 
    group_by(Topic) %>% 
    mutate(p =n/sum(n)) %>% 
    ungroup() %>% 
    filter(domainid == 0 & p ==1) %>% 
    mutate(finalDomain =  "Unknown")
  
)%>% 
  janitor::clean_names() 


disc_plot <- topic_info %>% 
  filter(topic !=-1) %>% 
  left_join(coordinates, by = "topic") %>% 
  left_join(dom_freqs ,by = "topic")  %>% 
  ggplot(aes(x = x, y = y, colour = final_domain, size= count
  ))+
  geom_point(alpha = .5)+
  scale_color_manual(values = RColorBrewer::brewer.pal(name = "Spectral", 
                                                       n = 10)[c(7,8,9,2,3,5)])+
  theme_void()+
  theme(panel.grid.minor = element_blank())+
  theme(panel.grid.major = element_blank())+
  theme(axis.text.y = element_blank(),
        axis.text.x = element_blank(),
        axis.title.y = element_blank(),
        axis.title.x = element_blank())+
  scale_size_continuous(range = c(2,10))+
  labs(color = "",size =""
       ,title = "B"
  )+
  guides(size = "none",
         color =guide_legend(override.aes = list(size = 5)))+
  theme(legend.position = "top")+
  theme(
    plot.title = element_text(margin = margin(b = -10, r = -5)) 
  )

disc_plot

########-language########


language_topic <- doc_topic %>% 
  group_by(language,Topic) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  group_by(Topic) %>% 
  mutate(p = n/sum(n)) %>% 
  ungroup() %>% 
  complete(Topic,language, fill = list(n = 0, p = 0))

language_topic <- language_topic%>% 
  janitor::clean_names() %>% 
  inner_join(coordinates, by = c("topic")) %>% 
  left_join(topic_info %>% select(topic,name,label,representation,count), by = "topic")

lang_plot <- language_topic %>% 
  filter(topic !=-1) %>% 
  filter(language == "en")  %>% 
  ggplot(aes(x = x, y = y, colour = p, size= count
  ))+
  geom_point(alpha = .5)+
  scale_color_viridis(option = "A", direction = 1,
                      begin = .2,end=.9,
                      labels = function(x) paste0(x*100,"%"))+
  theme_void()+
  theme(panel.grid.minor = element_blank())+
  theme(panel.grid.major = element_blank())+
  theme(axis.text.y = element_blank(),
        axis.text.x = element_blank(),
        axis.title.y = element_blank(),
        axis.title.x = element_blank())+
  scale_size_continuous(range = c(2,10))+
  labs(color = paste0("% Publications in\n", "English"),
       size =""
       ,title = "C"
  )+
  guides(size = "none")+
  theme(legend.position = "top")+
  theme(
    plot.title = element_text(margin = margin(b = -10, r = -5)) 
  )


########bivariate########

pub_country <- read_parquet( "data/openalex_sample/reference_filter_processed/country_pub_ojs_oa.parquet")

doc_country <- doc_topic %>% 
  left_join(pub_country, by = c("Pub_ID"))

topic_country <- doc_country %>% 
  filter(!is.na(country_code)) %>% 
  group_by(Topic,country_code) %>%
  summarise(n = n_distinct(Pub_ID)) %>%
  group_by(Topic) %>%
  mutate(p = n/sum(n)) %>%
  ungroup() %>%
  complete(Topic,country_code, fill = list(n = 0, p = 0)) %>%
  janitor::clean_names()


topic_country_group <- topic_country %>% 
  mutate(country_code = case_when(country_code == "AJ" ~ "AZ", country_code == "BU" ~ "BG",country_code == "CAU" ~ "US", country_code == "DCU" ~ "US",country_code == "MIU" ~ "US",country_code == "NHU" ~ "US", country_code == "NVU" ~ "US",country_code == "NYU" ~ "US",country_code == "OHU" ~ "US",country_code == "ORU" ~ "US",country_code == "ONC" ~ "CA",country_code == "CB" ~ "KH",country_code == "ENK" ~ "GB",country_code == "KO" ~ "KR", country_code == "KU" ~ "KW", country_code == "PO" ~ "PT", country_code == "QUC" ~ "CA",country_code == "RM" ~ "MH", country_code == "SP" ~ "ES", country_code == "TS" ~ "TN",country_code == "TU" ~ "TR",country_code == "TXU" ~ "US",country_code == "VAU" ~ "US",country_code == "VM" ~ "VN",TRUE ~ country_code)) %>% 
  mutate(continent = countrycode(sourcevar = country_code,
                                 origin = "iso2c",
                                 destination = "un.regionsub.name")) %>% 
  mutate(continent = case_when(country_code == "TW" ~ "Eastern Asia",
                               country_code == "XK" ~ "Eastern Europe",
                               TRUE ~ continent)) %>% 
  #pull(continent)%>% unique()
  #regroup
  #like Castro Torres
  #https://unstats.un.org/sdgs/indicators/regional-groups/
  mutate(region = case_when(continent %in% c("Southern Europe"  ,
                                             "Western Europe"   ,
                                             "Australia and New Zealand",
                                             "Eastern Europe",
                                             "Northern America",
                                             "Northern Europe"           ) ~ "Europe, North America, Australia and New Zealand",
                            TRUE ~ "Global South")) %>% 
  group_by(topic,region) %>% 
  summarise(n = sum(n)) %>% 
  group_by(topic) %>% 
  mutate(p =n/sum(n))


topic_origin <- doc_topic %>% 
  group_by(origin,Topic) %>% 
  summarise(n = n_distinct(Pub_ID)) %>% 
  group_by(Topic) %>% 
  mutate(p = n/sum(n)) %>% 
  ungroup() %>% 
  complete(Topic,origin, fill = list(n = 0, p = 0)) %>% 
  janitor::clean_names()


ojs <- topic_origin %>% 
  complete(topic,origin, fill = list(p = 0,n = 0)) %>% 
  filter(origin == "ojs") %>% 
  select(topic,n,"p_ojs" = "p") %>% 
  select(-n)


global_north <- topic_country_group %>% 
  filter(region == "Europe, North America, Australia and New Zealand") %>% 
  select(-region,-n) %>% 
  rename("p_north" = "p")

df <- topic_info %>% 
  mutate(label = str_replace(label, "UMKM", "MSME")) %>% 
  left_join(coordinates, by = "topic") %>% 
  left_join(ojs, by = "topic") %>% 
  left_join(global_north, by = "topic")


cuts_ojs <- quantile(df$p_ojs,
                     probs = c(0, 1/3, 2/3, 1),
                     na.rm = TRUE)

cuts_north <- quantile(df$p_north,
                       probs = c(0, 1/3, 2/3, 1),
                       na.rm = TRUE)

df_bi <- df %>%
  mutate(
    ojs_bin = cut(
      p_ojs,
      breaks = cuts_ojs,
      include.lowest = TRUE,
      labels = 1:3
    ),
    north_bin = cut(
      p_north,
      breaks = cuts_north,
      include.lowest = TRUE,
      labels = 1:3
    ),
    bi_class = factor(
      paste0(ojs_bin, "-", north_bin),
      levels = c("1-1", "1-2", "1-3",
                 "2-1", "2-2", "2-3",
                 "3-1", "3-2", "3-3")
    )
  )


#just random
n_g <- 12
set.seed(666)

interesting <- c(
  #v <- 
  df_bi %>%
    group_by(bi_class) %>% 
    slice_sample(n = n_g) %>% 
    pull(topic)
) %>% unique()

#excess ukraine
interesting <- interesting[!interesting %in%c(202,352,461,556,630,1665,1502,
                                              #and non-inf
                                              1191,233,940,1048,2602,2611,90,986,1268)]

#add examples in empty area
interesting <- c(interesting,840,1949,1756,2256,382,518,2061)

#add examples of our divides
interesting <- c(interesting,
                 2115,798, #high-high social sciences
                 2318,487,599,1893, #low-high social sciences
                 1256,1221, #ojs life sciences
                 2518,2654, #mid-mid medicine
                 2491,2667,#ojs medicine
                 1967 #OJS physical
)

# df_bi %>%
#   count(ojs_bin, north_bin)


bi_palette <- c(
  "1-1" = "#e8e8e8",
  "1-2" = "#ace4e4",
  "1-3" = "#5ac8c8",
  
  "2-1" = "#dfb0d6",
  "2-2" = "#a5add3",
  "2-3" = "#5698b9",
  
  "3-1" = "#be64ac",
  "3-2" = "#8c62aa",
  "3-3" = "#3b4994"
)




p_scatter <- ggplot(df_bi, aes(x = x, y = y, size = count)) +
  geom_point(aes(color = bi_class),alpha = .7) +
  scale_color_manual(values = bi_palette, guide = "none") +
  geom_text_repel(data = subset(df_bi,topic %in%interesting),
                  aes(x = x, y = y,label = str_wrap(label,15)
                  ),
                  size = 3, fontface = 'bold', color = "black",alpha = 1,
                  segment.alpha = 1,
                  force = 30,
                  max.overlaps = 100,
                  bg.color = "white",
                  bg.r = 0.05,
                  min.segment.length = 0.01,
                  segment.size = 0.2,
                  nudge_y = .3,
                  seed = 555
  )+
  theme_void() +
  scale_size_continuous(range = c(3,10), guide = "none")+
  labs(x = "", y = "", fill = "Bivariate class"
       ,title = "A"
  )+
  theme(
    plot.title = element_text(margin = margin(b = -10, r = -5)) 
  )

p_scatter

# True 3x3 legend matrix
legend_df <- expand.grid(
  p_north_bin = 1:3,
  p_ojs_bin = 1:3
) %>%
  mutate(
    bi_class = factor(
      paste(p_ojs_bin,p_north_bin, sep = "-"),
      levels = names(bi_palette)
    ),
    cell_label = paste0(
      c("Low", "Mid", "High")[p_north_bin], "\n",
      c("Low", "Mid", "High")[p_ojs_bin]
    )
  )

p_legend <- ggplot(legend_df, aes(x = p_north_bin, 
                                  y = p_ojs_bin, 
                                  fill = bi_class)) +
  geom_tile(color = "white", linewidth = 0.7) +
  geom_text(aes(label = cell_label), size = 3) +
  scale_fill_manual(values = bi_palette, guide = "none") +
  scale_x_continuous(
    breaks = 1:3,
    labels = c("Low", "Mid", "High"),
    expand = c(0, 0)
  ) +
  scale_y_continuous(
    breaks = 1:3,
    labels = c("Low", "Mid", "High"),
    expand = c(0, 0)
  ) +
  coord_equal() +
  labs(x = "% Global North", y = "% OJS") +
  theme_minimal(base_size = 11) +
  theme(
    panel.grid = element_blank(),
    axis.ticks = element_blank()
  )

biv <- (p_scatter +
          inset_element(
            p_legend,
            left = .50,
            bottom = .85,
            right = .93,
            top = 1.08
          )) 

###combine#####

context <- disc_plot/lang_plot

biv + context + plot_layout(widths = c(.7, .3))

ggsave("results/first_submission/fig4.png",bg = "white", 
       width = 15, height = 10)


###supplementary topic space#####

pal <- wes_palette("Zissou1", 100, type = "continuous")

ind_plot <- topic_info %>% 
  filter(topic !=-1) %>% 
  left_join(coordinates, by = "topic") %>% 
  left_join(topic_origin %>% 
              complete(topic,origin, fill = list(p = 0,n = 0))
            ,by = "topic") %>% 
  filter(origin == "ojs") %>% 
  ggplot(aes(x = x, y = y, colour = p, size= count
  ))+
  geom_point(alpha = .5)+
  scale_color_gradientn(colours = pal,
                        labels = function(x) paste0(x*100,"%"))+
  theme_void()+
  theme(panel.grid.minor = element_blank())+
  theme(panel.grid.major = element_blank())+
  theme(axis.text.y = element_blank(),
        axis.text.x = element_blank(),
        axis.title.y = element_blank(),
        axis.title.x = element_blank())+
  scale_size_continuous(range = c(2,10))+
  labs(color = "% in \nOJS",size =""
       ,title = "A"
  )+
  guides(size = "none")+
  theme(legend.position = "top")


global_north <- topic_info %>% 
  filter(topic !=-1) %>% 
  left_join(coordinates, by = "topic") %>% 
  left_join(topic_country_group %>% 
              filter(region == "Europe, North America, Australia and New Zealand"),
            by="topic") %>% 
  ggplot(aes(x = x, y = y, colour = p, size= count
  ))+
  geom_point(alpha = .5)+
  scale_color_viridis(option = "G",begin = .1,
                      direction = 1,
                      labels = function(x) paste0(x*100,"%"))+
  theme_void()+
  scale_size_continuous(range = c(2,10))+
  theme(panel.grid.minor = element_blank())+
  theme(panel.grid.major = element_blank())+
  theme(axis.text.y = element_blank(),
        axis.text.x = element_blank(),
        axis.title.y = element_blank(),
        axis.title.x = element_blank())+
  labs(colour = paste0("Published in a journal \nin: ",  "Europe, North America, \nAustralia or New Zealand")
       ,title = "B"
  )+
  guides(size = "none")+
  theme(legend.position = "top")


# disc_plot <- disc_plot+
#   theme(
#   plot.title = element_text(margin = margin(b = 0, r = 0)) 
# )
# 
# lang_plot <- lang_plot+
#   theme(
#     plot.title = element_text(margin = margin(b = 0, r = 0)) 
#   )
# 
# (ind_plot + disc_plot) / (lang_plot + global_north)
# 
# ggsave("results/first_submission/sup3.png",bg = "white", 
#        width = 10, height = 10)

ind_plot + global_north

ggsave("results/first_submission/sup3.png",bg = "white",
       width = 12, height = 6)
