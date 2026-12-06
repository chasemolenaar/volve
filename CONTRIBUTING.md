# Contributing to Volve

**This document lays out the general guidelines, rules, and recommendations for contributors to follow. If you are interested in contributing, this is the right place to start.**

## Introduction

Welcome! First, we appreciate your interest in contributing. This project is still in early stages of development, so finding something to work on as a new contributor might feel a bit tedious. We hope to get that sorted out as the library takes its form. For now, it may be some time before issues and more definitive documentation are available to work with.

## AI Usage (Generated Code)

We are not against the usage of AI to help with development, with the exception that every line of code must be audited, tested, and understood by the contributor before submitting a PR. Doing so helps with the reviewing process, and makes it much more likely that the changes will be accepted or receive feedback. Thank you for understanding.

## Code/Comment Guide

Being a Python library, [PEP 8](https://peps.python.org/pep-0008/) is the go-to reference for styling conventions. However, contributors to Volve should try to adhere to the following rules and principles as well:

- In general, comments should tell the reader/reviewer what is happening, not how. The "how" should be self documented by clear code.
- Every top-level module, function, or class should be given a `docstring` that briefly describes its process or role. Class methods that are short and simple may omit comments; but as a general rule to follow: methods longer than 10 lines should be commented.
- Type hints should be used with all callable objects. The return and parameter types are required. Anything user facing must be completely explicit in this manner. It's also encouraged to use type hints in cases where it can help with the code reviewing process. For example: calling a function/method from outside the current module, and assigning a mystery return value.
- Try not to exceed 80 columns per line, and definitely do not exceed 120.

In the future, this project may adopt a linting tool to help enforce some of the more strict styling rules.

***

