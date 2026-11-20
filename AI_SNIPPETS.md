these are AI snippets from this work that I dont want to forget but also dont want to represent as human authored.

"""
 A "float with a high and a low" can mean 2 different things:

 - A grid, with float as the app type. min=0, max=1, step="0.01", and the code holds a float. 101 points, 7 bits. This
   is Schema's compressed float: float32 | min = 0, max = 1, resolution = 0.01.
 - All IEEE floats in a range. min=0, max=1, no step. These are all the float32 values from 0 to 1, about 2^30 points,
   so 30 bits instead of 32. The index mapping from before still works: take the ordered index and subtract the index
   of min.
"""