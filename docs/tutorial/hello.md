# Hello World in Data Plane

## Types

A type is a plain object. Give it parameters, or use a short type name:

<!-- snippet: docs/tutorial/hello.py#types -->
```python
from dataplane.model import Bool, Number

health = Number(min=0, max=1000)
tag = Number.of("u12")
mass = Number.of("f32")
docked = Bool()
```
<!-- /snippet -->

`health` is 0 to 1000, `tag` is a 12-bit unsigned number, `mass` is an `f32`
in the application, and `docked` is true or false.

## Mistakes don't raise

A bad type still gives you a type. Lowering finds the problem, and
reports every problem at the end:

<!-- snippet: docs/tutorial/hello.py#bad_type -->
```python
from dataplane.model import Number

wide = Number.of("u129")
```
<!-- /snippet -->

`wide` is reported when it is lowered: a size of 129 is more than 128.
