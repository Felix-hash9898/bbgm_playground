args <- commandArgs(trailingOnly = TRUE)
folder <- if (length(args)) args[1] else "analysis/player-aging-calibration/results/pd9u_independent"
read_table <- function(name) read.csv(file.path(folder, "tables", paste0(name, ".csv")), encoding = "UTF-8")

c <- read_table("individual_seasons")
careers <- read_table("five_season_careers")
swings <- read_table("healthy_large_rating_swings")
archived <- read_table("archived_pd9_vs_pd9u")
ink <- "#172B3A"
grid <- "#D9E2EA"
palette <- c(NBA = "#273E55", OLD = "#BA7619", PD9U = "#007F81", PD9 = "#727D83")
bitmap_type <- if (Sys.info()[["sysname"]] == "Darwin") "quartz" else "cairo"
png(file.path(folder, "career_paths.png"), width = 1760, height = 1150,
    res = 144, type = bitmap_type, bg = "white")
par(mfrow = c(2, 3), mar = c(3.3, 3.85, 2.55, 1.0), oma = c(2.8, 0.5, 4.6, 0.5),
    bty = "l", fg = ink, col.axis = ink, col.lab = ink, col.main = ink,
    mgp = c(2.45, .68, 0), tcl = -.2, las = 1, lend = "round")

draw_path <- function(opener, player, metric, ylab, yrange, tag, qualifying_only = FALSE) {
    d <- subset(c, start == opener & name == player & season <= start + 9)
    if (qualifying_only) d[[metric]][is.na(d$mp82) | d$mp82 < 500] <- NA_real_
    ages <- range(d$age, na.rm = TRUE)
    plot(NA, xlim = ages, ylim = yrange, xlab = "Age", ylab = ylab, xaxt = "n",
         main = paste0(tag, "   ", player), cex.main = 1.04)
    axis(1, at = seq(ages[1], ages[2], by = 2))
    abline(h = axTicks(2), col = grid)
    for (arm in c("OLD", "PD9U", "NBA")) {
        g <- d[d$arm == arm, ]
        seeds <- unique(g$seed)
        for (j in seq_along(seeds)) {
            z <- if (is.na(seeds[j])) g else g[which(g$seed == seeds[j]), ]
            z <- z[order(z$age), ]
            lines(z$age, z[[metric]], type = "o", pch = if (arm == "NBA") 16 else 20,
                  cex = if (arm == "NBA") .68 else .55, lwd = if (arm == "NBA") 2.35 else 1.8,
                  col = palette[[arm]], lty = if (j == 2) 3 else 1)
        }
    }
}

d <- subset(careers, cohort == "historical_draft" & origin == start + 1)
ys <- sort(unique(d$start))
mat <- sapply(ys, function(y) c(
    mean(d$nba_mp5[d$start == y & d$arm == "OLD"]),
    mean(d$actual_mp5[d$start == y & d$arm == "OLD"]),
    mean(d$actual_mp5[d$start == y & d$arm == "PD9U"])
))
xs <- barplot(mat, beside = TRUE, col = palette[c("NBA", "OLD", "PD9U")], border = NA,
              yaxs = "i", ylim = c(0, 4940), names.arg = ys, xlab = "Draft class",
              ylab = "Five seasons of minutes", main = "A   Rookie opportunity")
text(as.vector(xs), as.vector(mat), labels = format(round(as.vector(mat)), trim = TRUE),
     pos = 3, cex = .61, col = ink)

draw_path(2018, "Jalen Brunson", "mp82", "Minutes per 82 team games", c(0, 3150), "B")
draw_path(2016, "Nikola Jokić", "ast36", "Assists per 36 minutes", c(0, 12.5), "C", TRUE)
draw_path(2011, "Tim Duncan", "mp82", "Minutes per 82 team games", c(0, 3200), "D")
draw_path(2011, "Kyle Korver", "tpa36", "Three-point attempts per 36", c(0, 10), "E", TRUE)

g <- aggregate(large_any ~ arm + age, subset(archived, age %in% 21:33), mean)
plot(NA, xlim = c(21, 33), ylim = c(0, .46), ylab = "Player-years with a large change",
     xlab = "Age entering the season", main = "", yaxt = "n")
axis(2, at = (0:4) / 10, labels = paste0(0:4 * 10, "%"))
abline(h = (0:4) / 10, col = grid)
abline(v = 28, col = "#9DAEB8", lty = 2)
for (arm in c("PD9", "PD9U")) {
    z <- g[g$arm == arm, ]
    lines(z$age, z$large_any, col = palette[[arm]], lwd = 2.1, type = "o", pch = 16, cex = .60)
}
mtext("F   Four creation ratings", side = 3, line = 1.03, cex = .83, font = 2, col = ink)
mtext("At least one change of 8+ rating points", side = 3, line = .1, cex = .62, col = ink)
legend("topright", legend = c("PD9 (archive)", "PD9U (archive)"), col = palette[c("PD9", "PD9U")],
       lty = 1, lwd = 2, bty = "n", cex = .68)

mtext("PD9U growth acceptance", side = 3, outer = TRUE, line = 2.45, cex = 1.7, font = 2, adj = .02, col = ink)
mtext("Native BBGM player paths  |  Historic starts in 2011, 2016 and 2018", side = 3, outer = TRUE,
      line = 1.10, cex = .89, adj = .02, col = ink)
mtext("NBA in navy   |   OLD in ochre   |   PD9U in teal   |   Dotted paths show the second seed",
      side = 1, outer = TRUE, line = 1.65, cex = .78, col = ink)
invisible(dev.off())
