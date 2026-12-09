args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 2)
paths <- read.csv(args[1], check.names=FALSE)
arms <- c("C4", "NO_SCORING", "SYMMETRIC_SCORING", "SCORING_GAINS", "SCORING_GAINS_EXTENDED")
labels <- c("C4", "Remove C3 scoring", "Symmetric headroom", "Positive practice", "Later positive practice")
skills <- c("ins", "dnk", "drb", "fg", "tp")
skill_labels <- c("Inside", "Dunk", "Handle", "Midrange", "Three")
colors <- c("#26384D", "#BDC6D0", "#75879B", "#25766D", "#C46D3A")

png(args[2], width=1550, height=810, res=145, type="quartz")
layout(matrix(c(1, 2, 3, 3), nrow=2, byrow=TRUE), heights=c(1, .13))
par(mar=c(4.6, 4.7, 4, 1.2), family="sans", col.axis="#334155", col.lab="#334155")
draw <- function(data, field, ymax, main, sub) {
  values <- sapply(skills, function(k) {
    rows <- data[data$skill == k, ]
    rows[[field]][match(arms, rows$arm)] * 100
  })
  barplot(values, beside=TRUE, axes=FALSE, axisnames=TRUE, col=colors, border=NA, ylim=c(0, ymax),
          ylab="Share of eligible windows (%)", names.arg=skill_labels, cex.names=.94,
          cex.lab=.93, main=main, cex.main=1.08, xaxs="i")
  axis(2, las=1, col=NA, at=seq(0, ymax, length.out=5), cex.axis=.88)
  mtext(sub, side=3, line=.36, cex=.64, col="#546478")
  abline(h=0, col="#8190A0", lwd=.7)
}
first <- subset(paths, horizon == 3 & band == "21-24" & sample == "same C4 inputs")
draw(first, "loss8", 20, "Sustained losses at age 21–24", "Established tools with stable physical ratings under C4")
second <- subset(paths, horizon == 3 & band == "25-29" & sample == "all paths")
draw(second, "gain8", 40, "Technical gains at age 25–29", "All fixed career paths with three years of follow-up")
par(mar=rep(0, 4))
plot.new()
legend("center", legend=labels, fill=colors, border=NA, horiz=TRUE, bty="n", cex=.75, x.intersp=.75)
invisible(dev.off())
