# Solana 1H Bars Sprint: Free 72h Net PnL Challenge

[![make.fun bounty](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![rank](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/benzplay/makefun-solana-1h-bars-dec16/rank.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![reward](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/benzplay/makefun-solana-1h-bars-dec16/reward.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)

Entry for the make.fun bounty
[Solana 1H Bars Sprint: Free 72h Net PnL Challenge](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397).

## Strategy

`main.py` (Python 3.13, standard library only, with the kit's
`vendor/makefun_bars.py` shim) is a deterministic long-only bot for
the `agent-fun/bars-replay/v1` harness. Every twelve tradable bars it
ranks the seven-symbol universe by a blend of 36h/24h/12h trailing
returns, keeps only symbols above their trend average with positive
momentum, and sizes exposure by market breadth: broad strength
earns four full 25% slots, weak breadth earns fewer, smaller slots
and leaves the rest in cash rather than donating it to a falling
market. That breadth gate is what lets it beat buy-and-hold when
the universe falls, while concentration in the strongest names is
what lets it keep up when the universe rises. Between rebalances,
an hourly risk check exits a position whose fast trend breaks, that
falls more than 4% from entry, or that drops more than 5.5% from
its peak close since entry. Sells are sent first; the buys they
fund follow on the next bar, since a sell's proceeds never fund a
buy in the same reply. No clock, environment, network, or unseeded
randomness is read, so the two grading runs agree byte for byte.

## License

MIT. See [LICENSE](LICENSE).
