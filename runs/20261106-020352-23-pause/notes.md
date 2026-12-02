Void (first version). The solo-stop cell hung for about 6 minutes and was interrupted by hand. At the time we thought processes could not recover after stop / cont;
it later turned out that the control thread in lib/rmctl.c blocks in fgets (holding the stdio lock) and deadlocks with glibc's stdio cleanup when the process exits. See 20261106-024240.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.
