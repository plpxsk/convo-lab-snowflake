# Project environment

Use the project's existing `.venv` virtual environment (Python 3.14.8) for Python commands and dependencies.

Activate it from the project root:

```sh
source .venv/bin/activate
```

Alternatively, run Python directly with `.venv/bin/python`.

In docs, assume venv is active, so commands should be like `python run.py` or `pip install requests` etc.

# docs

Especially for READMEs, but also in other docs, use short bullets, one idea per line, no long paragraphs.

# implementation notes

Write the code with human readers in mind

Write code with long term maintenance in mind

Prefer canonical and battle-tested technologies and frameworks in a tech stack

Simple is better than complex. Readability counts

For architecture doc, add some brief actual code snippets so I can get a better feel for the implementation

Try to follow this:

The Zen of Python, by Tim Peters

Beautiful is better than ugly.
Explicit is better than implicit.
Simple is better than complex.
Complex is better than complicated.
Flat is better than nested.
Sparse is better than dense.
Readability counts.
Special cases aren't special enough to break the rules.
Although practicality beats purity.
Errors should never pass silently.
Unless explicitly silenced.
In the face of ambiguity, refuse the temptation to guess.
There should be one-- and preferably only one --obvious way to do it.
Although that way may not be obvious at first unless you're Dutch.
Now is better than never.
Although never is often better than *right* now.
If the implementation is hard to explain, it's a bad idea.
If the implementation is easy to explain, it may be a good idea.
Namespaces are one honking great idea -- let's do more of those!
