load_parquet_shards <- function(name_part, dir_path) {
  if (!is.character(name_part) || length(name_part) != 1 || !nzchar(name_part)) {
    stop("`name_part` must be a non-empty character string.")
  }
  
  if (!is.character(dir_path) || length(dir_path) != 1 || !nzchar(dir_path)) {
    stop("`dir_path` must be a non-empty character string.")
  }
  
  if (!dir.exists(dir_path)) {
    stop("Directory does not exist: ", dir_path)
  }
  
  if (!requireNamespace("arrow", quietly = TRUE)) {
    stop("Package `arrow` is required. Install it with install.packages('arrow').")
  }
  
  if (!requireNamespace("dplyr", quietly = TRUE)) {
    stop("Package `dplyr` is required. Install it with install.packages('dplyr').")
  }
  
  file_pattern <- file.path(normalizePath(dir_path, mustWork = TRUE), paste0(name_part, "_*.parquet"))
  parquet_files <- sort(Sys.glob(file_pattern))
  
  if (length(parquet_files) == 0) {
    stop(
      "No parquet files matched pattern: ", file_pattern,
      "\nExpected files like: ", name_part, "_0001.parquet"
    )
  }
  
  dplyr::bind_rows(lapply(parquet_files, arrow::read_parquet))
}
