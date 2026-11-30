<p align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./dark.png">
  <img width="78%" alt="102_full_frame_4800_new_eth_jacks_alpha_crop" src="https://github.com/user-attachments/assets/9bfc6fc5-3cfb-4476-9d37-71b5673a981e" />
</picture>
</p>

# dataplane
dataplane is an netcode library for everything from vehicles to multiplayer games.

## Conclusions
always LE, just pretend BE doesnt exist (sorry uh powerpc?).
We dont actually NEED floats.

I want the general form of type niching / radix encoding
we follow hintjens cheap / nasty split: schema evolution is for chumps
instead of schema evolution, control messages off the data plane can cordinate getting to the same schema, a version header in every PDU (seperate from PDU id) (or something like that)

unbounded collections should never exist ever. everything should work with static allocation.
Ideally aiming for costant work.

A PDUs size is bounded but not fixed. TUs on the wire do not pad out to the largest variant.
