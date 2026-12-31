#!/bin/bash
# After "under.py --seats" with the same rims: mount, then all from covers on (the split corners stay where they are).
sed 's/^step splits /#&/; s/^step rims /#&/' loop/chain.sh > loop/chain_seats.sh; bash loop/chain_seats.sh mount
