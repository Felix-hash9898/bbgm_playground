args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 3)
root <- args[1]
candidate_folder <- args[2]
candidate_arm <- args[3]
base <- file.path(root, "results", "v1")
candidate <- file.path(root, "results", candidate_folder)

read_csv <- function(dir, file) read.csv(file.path(dir, file), check.names = FALSE)
palette <- c("#6C7186", "#A96136", "#B8CDDE", "#205A82", "#26816A")
labels <- c("OLD", "PD9U", "V1", sub("CODEX_", "", candidate_arm), "NBA")
arms <- c("OLD", "PD9U", "CODEX_V1", candidate_arm, "NBA")
ink <- "#1F3546"

combine <- function(file) {
  a <- read_csv(base, file)
  b <- read_csv(candidate, file)
  rbind(a, b[b$arm == candidate_arm, , drop = FALSE])
}

rookie <- combine("draft_exposure_same_years.csv")
rookie <- rookie[rookie$round == 1, ]
rookie <- sapply(c(2011, 2018), function(s) {
  d <- rookie[rookie$start == s, ]
  d$rookie_median[match(arms, d$arm)]
})

career <- combine("development/multiyear_readout.csv")
career <- career[career$context == "all" & career$pooling == "pooled", ]
get_metric <- function(metric, age, col) {
  x <- career[career$age_band == age & career$metric == metric, ]
  x[match(arms, x$arm), col]
}

draw <- function(values, names, heading, description, axis_label, limits, axis_ticks, digits) {
  points <- barplot(values, beside = TRUE, col = palette, border = NA, names.arg = names,
                    axes = FALSE, axis.lty = 0, ylim = limits, ylab = axis_label,
                    cex.names = 0.92, cex.lab = 0.84)
  axis(2, at = axis_ticks, cex.axis = 0.93, tck = 0)
  text(points, values, formatC(values, digits = digits, format = "f"), pos = 3, offset = 0.5, cex = 0.79)
  mtext(heading, side = 3, adj = 0, line = 2.1, font = 2, cex = 0.94)
  mtext(description, side = 3, adj = 0, line = 0.9, font = 1, cex = 0.78)
}

png(file.path(root, "results", "calibration.png"), width = 1660, height = 660, res = 125,
    type = if (capabilities("aqua")) "quartz" else getOption("bitmapType"), bg = "#FAFCFD")
par(mfrow = c(1, 3), oma = c(2.8, 0.5, 2.1, 0.5), mar = c(4.0, 3.8, 4.2, 1.2),
    mgp = c(2.5, 0.60, 0), col.axis = ink, col.lab = ink, fg = ink, col = ink, las = 1)

draw(rookie, c("2011 opening", "2018 opening"), "First-round rookie minutes",
     "Five-season cohorts with the same draft years", "Median in the rookie season", c(0, 1240),
     seq(0, 1200, 300), 0)
draw(matrix(get_metric("usage_proxy", "21–23", "sd"), ncol = 1), "Ages 21–23", "Young players' offensive roles",
     "Change between two multi-season blocks", "SD of possessions ended / 36", c(0, 3.3), seq(0, 3, 1), 2)
draw(matrix(100 * get_metric("free_throw_pct", "30–32", "fall5pp"), ncol = 1), "Ages 30–32",
     "Sustained veteran free-throw decline", "Each two-year block has 250+ attempts", "Share falling at least 5 pp (%)",
     c(0, 34), seq(0, 30, 10), 1)

mtext("Independent Growth calibration", outer = TRUE, side = 3, adj = 0.015, line = 0.48,
      font = 2, cex = 1.13)
par(xpd = NA)
legend("bottom", inset = c(0, -0.25), legend = labels, fill = palette, border = NA, bty = "n", horiz = TRUE,
       cex = 0.91, x.intersp = 0.4, y.intersp = 1)
invisible(dev.off())
