Third version (rmctl uses read(), and kill hits the real process): all cells finished normally, nothing hung. Pausing now means "set the time slice to 0 / 1".
Observations: under p2, ts 0 / ts 1 pause p0 for about 1 s (20 s for the long pause), during which p1 is on the card 91.6%; under p2-full, p0 still gets about 11 µs per round;
under solo, ts 0 does not pause; all check results correct; stop / cont have no effect; preempt swaps out in about 180–210 µs; il / rt all st=27.
