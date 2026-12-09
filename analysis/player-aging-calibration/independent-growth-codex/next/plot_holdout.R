args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2)

holdout <- args[1]
read_result <- function(file) read.csv(file.path(holdout, file), stringsAsFactors = FALSE)
variants <- c("CODEX_V5", "ENTRY", "NBA")
palette <- c("#64748B", "#087D71", "#B75A21")
starts <- c(2011, 2018)

roles <- read_result("performance_tails.csv")
roles <- subset(roles, age_band == "21–23" & metric == "usage_proxy" & scope == "all" & position == "all")
nba_roles <- subset(roles, arm == "NBA")
stopifnot(nrow(nba_roles) == 1)
roles <- rbind(roles, transform(nba_roles, start = starts[1]), transform(nba_roles, start = starts[2]))
rookies <- subset(read_result("rookie_age_by_pick.csv"), draft_age_group == "≤20" & pick_band == "11–20")
veterans <- subset(read_result("career_exit.csv"), age_band == "33–35" & stratum == "1800+" & horizon == 3)
teams <- subset(read_result("league_competition.csv"), scope == "shared years")
teams <- aggregate(spread ~ arm + start, teams, mean)

device <- if (Sys.info()[["sysname"]] == "Darwin") "quartz" else "cairo"
png(args[2], width = 1500, height = 1030, res = 155, type = device, bg = "white")
par(mfrow = c(2, 2), mar = c(3.8, 5, 3, 1.1), oma = c(3, 0, 1.2, 0), family = "sans",
    mgp = c(2.75, .65, 0))

panel <- function(table, column, title, unit, format, marks = NULL) {
  measurements <- vapply(starts, function(anchor) {
    group <- subset(table, start == anchor & arm %in% variants)
    stopifnot(all(variants[1:2] %in% group$arm), !anyDuplicated(group$arm))
    group[[column]][match(variants, group$arm)]
  }, numeric(length(variants)))
  top <- max(measurements, na.rm = TRUE)
  ticks <- if (is.null(marks)) pretty(c(0, top * 1.13), n = 4) else marks
  ticks <- ticks[ticks >= 0]
  ymax <- max(ticks, top * 1.14)
  plot(NA, xlim = c(0.55, 2.45), ylim = c(0, ymax), xlab = "Opening year",
       ylab = unit, bty = "n", xaxt = "n", yaxt = "n")
  axis(1, at = c(1, 2), labels = starts, lwd = 0, lwd.ticks = 1)
  axis(2, at = ticks, labels = format(ticks), las = 1, cex.axis = .83, lwd = 0)
  abline(h = ticks, col = "#E2E6EB")
  title(title, adj = 0, cex.main = 1)
  for (i in seq_along(variants)) {
    pos <- seq_along(starts) + (i - 2) * .21
    points(pos, measurements[i, ], pch = c(15, 16, 17)[i], cex = 1.25, col = palette[i])
    text(pos, measurements[i, ], labels = format(measurements[i, ]), pos = 3, offset = .45,
         cex = .73, col = palette[i])
  }
}

pct <- function(x) paste0(round(x * 100), "%")
panel(roles, "gains", "Age 21–23: large usage gains", "At least 3 more possessions per 36", pct)
panel(rookies, "median_minutes", "Draft age ≤20: picks 11–20", "Rookie minutes, 82-game pace",
      function(x) format(round(x), big.mark = ",", trim = TRUE))
panel(veterans, "played", "Age 33–35: still active after three years", "Previously ≥1,800 minutes",
      pct, seq(0, 1, .25))
panel(teams, "spread", "Team win percentage spread", "Season win percentage SD",
      function(x) sprintf("%.2f", x))

par(fig = c(0, 1, 0, 1), oma = rep(0, 4), mar = rep(0, 4), new = TRUE)
plot.new()
legend(.5, .033, xjust = .5, yjust = .5, legend = c("V5", "C4", "NBA"),
       pch = c(15, 16, 17), col = palette, horiz = TRUE, bty = "n", cex = .93)
invisible(dev.off())
