# 600 DPI Bivariate Kernel Density & Marginal Ridge Plot (ggplot2)
args <- commandArgs(trailingOnly = TRUE)
csv_path <- args[1]
out_png  <- args[2]
out_pdf  <- args[3]
x_label  <- args[4]
y_label  <- args[5]

suppressPackageStartupMessages({
  library(ggplot2)
})

df <- read.csv(csv_path)

p <- ggplot(df, aes(x = X_Var, y = Y_Var)) +
  stat_density_2d(aes(fill = after_stat(level)), geom = "polygon", alpha = 0.75, color = "white", linewidth = 0.25) +
  geom_point(size = 1.3, alpha = 0.45, color = "#111111") +
  geom_smooth(method = "loess", formula = y ~ x, color = "#D55E00", se = TRUE, linewidth = 1.0) +
  scale_fill_viridis_c(option = "mako", direction = -1, name = "Kernel\nDensity") +
  labs(
    title = "Bivariate Kernel Density Topology & Non-Parametric Trajectory",
    x = x_label,
    y = y_label
  ) +
  theme_classic(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 11.5),
    legend.position = "right"
  )

ggsave(out_png, plot = p, width = 7.2, height = 5.0, dpi = 600, bg = "white")
ggsave(out_pdf, plot = p, width = 7.2, height = 5.0, bg = "white")
