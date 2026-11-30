
<img width="4800" height="3201" alt="100_full_frame_4800_wear_pass" src="https://github.com/user-attachments/assets/b816d357-63f4-41aa-8b31-6d4648efd491" />


# Conclusions
always LE, just pretend BE doesnt exist (sorry uh powerpc?).
We dont actually NEED floats.

I want the general form of type niching / radix encoding
we follow hintjens cheap / nasty split: schema evolution is for chumps
instead of schema evolution, control messages off the data plane can cordinate getting to the same schema, a version header in every PDU (seperate from PDU id) (or something like that)

unbounded collections should never exist ever. everything should work with static allocation.
Ideally aiming for costant work.

A PDUs size is bounded but not fixed. TUs on the wire do not pad out to the largest variant.
