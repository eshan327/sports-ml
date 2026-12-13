# Unpack only identity, UTC times and moneylines. Retrosheet supplies all labels.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2)
load(args[1])
g <- MLB2016
stopifnot(!anyDuplicated(g$GameID), !anyNA(g$EventDateTimeUTC))
n <- vapply(g$Lines, nrow, integer(1))
column <- function(key) unlist(lapply(g$Lines, function(x) as.numeric(x[[key]])))
options(digits = 16)
write.csv(data.frame(
  id = rep(g$GameID, n),
  start = rep(as.numeric(g$EventDateTimeUTC), n),
  home = rep(g$HomeTeam, n),
  away = rep(g$AwayTeam, n),
  game_number = rep(g$DoubleHeaderGame, n),
  stamp = column("EnteredDateTimeUTC"),
  home_us = column("MoneyUS2"),
  away_us = column("MoneyUS1")
), args[2], row.names = FALSE, na = "")
