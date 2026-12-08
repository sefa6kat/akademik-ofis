# 600 DPI Bivariate Kernel Density & Non-Parametric Trajectory (ggplot2)
args <- commandArgs(trailingOnly = TRUE)

csv_path <- if (length(args) >= 1 && nzchar(args[1])) args[1] else "data.csv"
out_png  <- if (length(args) >= 2 && nzchar(args[2])) args[2] else "Figure_Bivariate_KDE.png"
out_pdf  <- if (length(args) >= 3 && nzchar(args[3])) args[3] else "Figure_Bivariate_KDE.pdf"
x_label  <- if (length(args) >= 4 && nzchar(args[4])) args[4] else "Predictor Variable (X)"
y_label  <- if (length(args) >= 5 && nzchar(args[5])) args[5] else "Response Variable (Y)"

suppressPackageStartupMessages({
  library(ggplot2)
  library(viridisLite)
})

raw_df <- read.csv(csv_path, check.names = FALSE, stringsAsFactors = FALSE)

if (all(c("X_Var", "Y_Var") %in% names(raw_df))) {
  x_col <- "X_Var"
  y_col <- "Y_Var"
} else {
  num_cols <- names(raw_df)[vapply(raw_df, is.numeric, logical(1))]
  if (length(num_cols) < 2) {
    stop("CSV dosyasinda en az iki sayisal sutun bulunamadi.")
  }
  x_col <- num_cols[1]
  y_col <- num_cols[2]
}

df <- data.frame(
  X_Var = suppressWarnings(as.numeric(raw_df[[x_col]])),
  Y_Var = suppressWarnings(as.numeric(raw_df[[y_col]]))
)
df <- df[complete.cases(df) & is.finite(df$X_Var) & is.finite(df$Y_Var), , drop = FALSE]

if (nrow(df) < 3) {
  stop("Gecerli sayisal satir sayisi grafik uretimi icin yetersiz.")
}

p <- ggplot(df, aes(x = X_Var, y = Y_Var)) +
  stat_density_2d(
    aes(fill = after_stat(level)),
    geom = "polygon",
    alpha = 0.75,
    color = "white",
    linewidth = 0.25
  ) +
  geom_point(size = 1.3, alpha = 0.45, color = "#111111") +
  scale_fill_viridis_c(option = "mako", direction = -1, name = "Kernel\nDensity") +
  labs(
    title = "Bivariate Kernel Density Topology & Non-Parametric Trajectory",
    x = if (length(args) >= 4 && nzchar(args[4])) x_label else x_col,
    y = if (length(args) >= 5 && nzchar(args[5])) y_label else y_col
  ) +
  theme_classic(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 11.5),
    legend.position = "right"
  )

if (nrow(df) >= 10) {
  p <- p + geom_smooth(
    method = "loess",
    formula = y ~ x,
    color = "#D55E00",
    se = TRUE,
    linewidth = 1.0
  )
} else {
  p <- p + geom_smooth(
    method = "lm",
    formula = y ~ x,
    color = "#D55E00",
    se = TRUE,
    linewidth = 1.0
  )
}

dir.create(dirname(out_png), showWarnings = FALSE, recursive = TRUE)
dir.create(dirname(out_pdf), showWarnings = FALSE, recursive = TRUE)

ggsave(out_png, plot = p, width = 7.2, height = 5.0, dpi = 600, bg = "white")
ggsave(out_pdf, plot = p, width = 7.2, height = 5.0, bg = "white")
