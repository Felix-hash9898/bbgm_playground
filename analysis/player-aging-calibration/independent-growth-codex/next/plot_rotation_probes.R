args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2)

probes <- read.csv(args[1], stringsAsFactors = FALSE)
players <- c(
  "simonan01" = "Anfernee Simons",
  "vandeja01" = "Jarred Vanderbilt",
  "browntr01" = "Troy Brown Jr.",
  "okogijo01" = "Josh Okogie",
  "korveky01" = "Kyle Korver",
  "jamesle01" = "LeBron James"
)
arms <- c("V5", "role")
color <- c("V5" = "#59667B", "role" = "#007D68")
display <- probes[probes$id %in% names(players) & probes$arm %in% arms, ]
stopifnot(nrow(display) == length(players) * length(arms) * 2, all(display$n == 12))

device <- if (Sys.info()[["sysname"]] == "Darwin") "quartz" else "cairo"
png(args[2], width = 1200, height = 650, res = 144, type = device, bg = "white")
par(mar = c(5.8, 9.6, 2.1, 1.1), family = "sans", mgp = c(2.2, .65, 0))
levels <- rev(seq_along(players))
plot(
  NA, xlim = c(0, 40), ylim = c(0.35, 6.65), xlab = "Actual minutes per game",
  ylab = "", bty = "n", yaxt = "n", xaxt = "n"
)
abline(v = seq(0, 40, 10), col = "#E2E6EB")
axis(1, at = seq(0, 40, 10), lwd = 0, lwd.ticks = 1, col.ticks = "#A6AEBB")
axis(2, at = levels, labels = unname(players), las = 1, tick = FALSE, cex.axis = .85)
title("Automatic and assigned rotation with the same roster", cex.main = 1, adj = 0)

for (i in seq_along(players)) {
  for (arm in arms) {
    selected <- display[display$id == names(players)[i] & display$arm == arm, ]
    minutes <- setNames(selected$minutes, selected$mode)
    y <- levels[i] + if (arm == "V5") 0.13 else -0.13
    segments(minutes["auto"], y, minutes["fixed"], y, col = color[arm], lwd = 1.7)
    points(minutes["auto"], y, col = color[arm], pch = 16, cex = .95)
    points(minutes["fixed"], y, col = color[arm], pch = 21, bg = "white", cex = .95, lwd = 1.4)
  }
}
legend(
  "bottomleft", inset = c(0, -.31), legend = c("V5 auto", "V5 assigned", "C3 auto", "C3 assigned"),
  col = rep(color, each = 2), pch = c(16, 21, 16, 21), pt.bg = "white",
  bty = "n", xpd = NA, horiz = TRUE, cex = .82
)
invisible(dev.off())
