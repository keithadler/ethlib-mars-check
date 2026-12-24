I checked ethereum/EthLib two ways. Does it cover Ethereum? And would any of it break between Mars and Earth?

Short answer: it now covers most of what I looked for, the library itself is fine on Mars, and Ethereum's consensus is not.

WHAT IT COVERS

I read the source, not the README. Against my own 16-item list of Ethereum building blocks, EthLib defines 15: BLS signatures, KZG and PeerDAS, SHA-256, Keccak-256, secp256k1, RLP, SSZ, the trie, the libp2p varint, the EVM, the beacon state transition and fork choice.

The one missing is XMSS, the post-quantum signature scheme. It was there in October and was removed on December 4.

It is moving fast. In October the same list came to 8 of 16.

Defined is not proved. EthLib's own count: at the newest fork, 1,684 consensus rules are mentioned by some theorem, and 107 have their main contract proved. No sorry, no axiom, no native_decide in the source.

THE LIBRARY ON MARS

Nothing in its source can read a clock, a network or randomness. A signature or a KZG proof checks the same 20 light-minutes away.

THE PROTOCOL ON MARS

Real NASA/JPL ephemeris, October 2026 to 2030: Mars is 5.4 to 21.2 light-minutes from Earth. Ethereum wants a vote within 4 seconds of a slot starting, and within 3 once the Gloas fork arrives, scheduled for January 26, 2027.

Every Ethereum number is read out of the consensus spec at a pinned commit, with its line.

A vote has to name the first block of its epoch, the target. A validator that signs on time can only do that if it is within 375 seconds of Earth. Mars never gets closer than 323.

So a Mars validator that follows the guide earns a target vote on 119 of 1,527 days, in at most 5 of 32 slots. Its penalties are bigger than its rewards every single day. At its very best it loses 59% of what a perfect validator would earn.

There is one trick. Ignore the deadline, wait for the target block to reach Mars, then sign. The vote gets home minutes late, but a block can still carry it until the end of the next epoch. That nets 22% of a perfect validator's rewards on 123 days, if proposers on Earth pick up votes that old. Past 378 seconds even that stops.

A head vote needs Mars within 6 seconds, whatever you try. Not once in these four years.

I proved these limits in Lean (core Lean, no Mathlib). And I ran the model against Ethereum's own executable spec: 5,690 votes compared, 0 disagreements.

WHAT STILL WORKS

A light client: 5 to 21 minutes behind Earth, on about 32 bits a second. Ordinary transactions too, seen finalized from Mars in 24 to 62 minutes. 13 to 19 of those are Ethereum's own wait for finality. The rest is the speed of light.

Both stop for about two weeks every two years, when the Sun is in the way.

WHAT ALSO DOESN'T

Data availability sampling in time to vote: the columns arrive 323 seconds late at best. And a full node at the blob cap: 235 kbit/s for its sampled columns alone, against 2 kbit/s, the top command rate to NASA's Mars Reconnaissance Orbiter.

WHAT I DID NOT DO

I did not rebuild EthLib's proofs. Its own CI did at this commit, and passed. The link rate is one orbiter's, and a real Earth-Mars network would change it. I scored attestations only, on a healthy chain with a block in every slot. Mars also comes closer after 2030, down to 190 seconds in 2035. And this is Ethereum's consensus timing, not rollups or a design built for the distance.

Repo, data, tests and the four charts: github.com/keithadler/ethlib-mars-check

Hey diehard Ethereum people, I have a task for you.

I took EthLib and showed there's work to be done before money can move between Earth and Mars and back. Transactions can cross, slowly. Validating from Mars is the part that needs real work.

If this was useful and you feel like saying thanks, I'd happily accept a little ETH (it'd be my first).

Mars is far, but my wallet is right here:

0x88adFCaa8FFaC62618b34F87FBede6394C829B1e
