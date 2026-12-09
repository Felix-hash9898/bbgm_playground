args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[1] else "."
read_table <- function(name) {
  read.csv(file.path(root, "tables", paste0(name, ".csv")), check.names = FALSE)
}

primary <- read_table("native_technical_by_age")
archived <- read_table("historical_technical_by_age")
windows <- subset(read_table("historical_ability_windows"),
                  age_band == "24–27" & skill == "fg" & horizon == 4)
free_throws <- subset(read_table("native_veteran_free_throw_path"),
                     age_band %in% c("(28, 31]", "(31, 34]") & attempts_each == 250)

colors <- c(PD9U = "#135987", PD9 = "#B3602A", OLD = "#696487",
            NBA = "#268071", recent = "#A5D0C4")
ink <- "#24384A"
grid_color <- "#DEE6EC"
canvas <- "#FBFDFF"

bitmap <- if (capabilities("aqua")) "quartz" else getOption("bitmapType")
png(file.path(root, "personal_growth_findings.png"), width = 1680, height = 660,
    res = 128, type = bitmap, bg = canvas)
par(mfrow = c(1, 3), mar = c(5.2, 4.1, 4.8, 0.9), oma = c(1.0, 0.9, 2.1, 0.9),
    family = "sans", col.axis = ink, col.lab = ink, fg = ink, las = 1, mgp = c(2.6, 0.65, 0))

series <- list(subset(archived, arm == "PD9"), subset(archived, arm == "PD9U"),
               subset(primary, arm == "PD9U"))
series_colors <- colors[c("PD9", "PD9U", "PD9U")]
plot(NA, xlim = c(22, 31), ylim = c(0, 40), xlab = "Age entering Growth", ylab = "Share of Growth steps (%)",
     axes = FALSE, xaxs = "i", yaxs = "i")
abline(h = seq(0, 40, 10), col = grid_color)
abline(v = 27.5, col = "#9AA9B5", lty = 3)
axis(1, at = c(22, 24, 26, 27, 28, 30, 31), tck = -0.014)
axis(2, at = seq(0, 40, 10), tck = 0)
for (i in seq_along(series)) {
  s <- subset(series[[i]], age >= 22 & age <= 31)
  lines(s$age, s$rate * 100, col = series_colors[i], lwd = 2.4, lty = c(1, 1, 2)[i])
  points(s$age, s$rate * 100, col = series_colors[i], pch = c(16, 16, 1)[i], cex = 0.7)
}
mtext("Annual changes of 8+ rating points", side = 3, adj = 0, line = 2.3, font = 2, cex = 0.96, col = ink)
mtext("Any of four technical ratings", side = 3, adj = 0, line = 1.1, cex = 0.78, col = ink)
legend("topright", c("PD9 archive", "PD9U archive", "PD9U independent"),
       col = series_colors, lty = c(1, 1, 2), pch = c(16, 16, 1), cex = 0.71, bty = "n", lwd = 2)

draw_bars <- function(values, labels, fill, y_max, header, subtitle, series_labels, label_cex = 0.72) {
  mids <- barplot(values, beside = TRUE, names.arg = labels, col = fill, border = NA,
                  axes = FALSE, axis.lty = 0, plot = FALSE, cex.names = label_cex)
  barplot(values, beside = TRUE, names.arg = labels, col = fill, border = NA, axes = FALSE,
          axis.lty = 0, ylim = c(0, y_max), cex.names = label_cex, ylab = "Share of windows (%)")
  axis(2, at = seq(0, y_max, 10), tck = 0)
  text(mids, values, sprintf("%.1f", values), pos = 3, offset = 0.35, cex = 0.73, col = ink)
  mtext(header, side = 3, adj = 0, line = 2.3, font = 2, cex = 0.96, col = ink)
  mtext(subtitle, side = 3, adj = 0, line = 1.1, cex = 0.78, col = ink)
  legend("topright", series_labels, fill = fill, border = NA, cex = 0.72, bty = "n", ncol = 2)
}

age_24_27 <- windows[match(c("PD9", "PD9U"), windows$arm), ]
midrange <- with(age_24_27, cbind(gain10, loss10, one_year_count / n_large)) * 100
draw_bars(midrange, c("Net gain\n10+ pts", "Net loss\n10+ pts", "One year drives\na large change"),
          colors[c("PD9", "PD9U")], 43, "Four years of midrange development",
          "Windows starting at ages 24–27", c("PD9", "PD9U"))

ages <- c("(28, 31]", "(31, 34]")
veterans <- sapply(ages, function(age) {
  x <- subset(free_throws, age_band == age)
  value <- subset(x, sample == "all")
  c(value$at_least_5pp_fall[match(c("PD9U", "OLD", "NBA"), value$arm)],
    subset(x, arm == "NBA" & sample == "calendar2011plus")$at_least_5pp_fall)
}) * 100
draw_bars(veterans, c("Ages 29–31", "Ages 32–34"), colors[c("PD9U", "OLD", "NBA", "recent")], 40,
          "Veteran free-throw decline", "Falls of 5+ pp, with 250+ attempts in each block",
          c("PD9U", "OLD", "NBA", "NBA since 2011"), 0.86)

mtext("PD9U individual career audit", outer = TRUE, side = 3, adj = 0.015, line = 0.65,
      font = 2, cex = 1.18, col = ink)
mtext("Middle panel: one year drives a large change when it accounts for at least 70% of a net move of 10+ points.",
      outer = TRUE, side = 1, line = -0.1, adj = 0.015, cex = 0.72, col = ink)
invisible(dev.off())
