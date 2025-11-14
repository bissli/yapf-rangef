===============
yapf-rangef
===============

This is a small utility built on top of the `yapf`__ Python code
formatter to enable formatting of partial files.

Why?
====

This tool enables partial formatting of Python code using yapf. It's useful when you want to format specific sections of code without reformatting entire files. This is particularly helpful when contributing to codebases where you cannot control the entire file's formatting.

The tool accepts indented blocks, which means you can format an indented method inside a class, or a small block of code within a larger file.

Note that this tool is a stopgap measure, and you should avoid using it
if you can.

Usage

License
=======

BSD. See ``LICENSE.rst``.
