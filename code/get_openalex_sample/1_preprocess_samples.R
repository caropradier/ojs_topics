library(tidyverse)
library(readr)
library(arrow)



#folder_path <- "data/openalex_sample/extraction/reference_filter"
folder_path <- "data/openalex_sample/extraction/no_reference_filter"

file_list <- list.files(folder_path, pattern = "\\.parquet$", full.names = TRUE)

chunks <- split(file_list, ceiling(seq_along(file_list) / 20))



for (i in seq_along(chunks)) {
  message("Processing chunk ", i, " of ", length(chunks))
  
  chunk_data <- chunks[[i]] %>%
    lapply(read_parquet) %>%
    bind_rows() %>%
    mutate(domain = ifelse(is.na(domain), 0, domain)) %>%
    mutate(nchar = nchar(abstract)) %>% 
    filter(nchar > 100) %>% 
    select(-nchar) %>% 
    mutate(nchar = nchar(title)) %>% 
    filter(nchar > 10) %>% 
    select(-nchar)
  
  #out_path <- paste0("data/openalex_sample/first_clean/reference_filter/openalex_sample_chunk", i, ".parquet")
  out_path <- paste0("data/openalex_sample/first_clean/no_reference_filter/openalex_sample_chunk", i, ".parquet")
  write_parquet(chunk_data, out_path)
}


###get meta####


folder_path <- "data/openalex_sample/first_clean/reference_filter"
file_list <- list.files(folder_path, pattern = "\\.parquet$", full.names = TRUE)

oa_meta <- data.frame("id" = integer(),
                      "domain" = double(),
                      publication_year = integer())

for (i in seq(length(file_list))) {
  
  dis <- read_parquet(file_list[i]) %>% 
    select(id,domain,publication_year)
  
  oa_meta <- bind_rows(oa_meta, dis)
  
  
}

oa_meta <- oa_meta %>% unique()

write_parquet(oa_meta,"data/openalex_sample/meta_reference_filter.parquet")
