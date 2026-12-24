out: everyone/cs102_assignment2_brief.docx
masthead: CS102 Data Structures | Assignment 2
title: CS102 Assignment 2: Linked List Implementation
meta: Released in Week 8 · Due Friday 2 April 2027, 23:59 · 50 marks · Worth 15% of the course

## What you will build

Write a class called `LinkedList` in Python that stores its values in linked nodes. You will use what you learned in Lecture 5 (linked lists) and Lecture 2 (Big-O).

You may not use a Python list, `collections.deque` or any other library to store the values.

## Required methods

| Method | What it does |
|---|---|
| `push_front(value)` | Adds a value at the front of the list |
| `append(value)` | Adds a value at the end of the list |
| `remove_first(value)` | Removes the first node that holds the value. Returns True if a node was removed, and False if the value was not found |
| `reverse()` | Reverses the list in place, without creating a second list |
| `__len__()` | Returns the number of values, so that `len(my_list)` works |

`push_front` and `__len__` must run in O(1) time. In a comment above each method, state its running time in Big-O.

## Tests

Submit your own unit tests as well as your class. Include tests for an empty list, a list with one node, and a value that is not in the list. We also run a hidden set of tests on your code.

## What to hand in

1. `linkedlist.py`, with your class.
2. `test_linkedlist.py`, with your tests.
3. `README.txt`, with instructions for running your tests and a "Tools used" section.

Upload the three files to the CS102 course page as one zip file. You can upload as many times as you like before the deadline. We mark the latest version.

## Marking

The assignment is marked out of 50. We look at correctness, edge cases, running time, code quality and your tests. You receive the detailed marking sheet with your result.

## Rules

- **Your own work.** You may discuss ideas with other students, but the code must be yours. All submissions are checked with a code-similarity tool (Student Handbook, section 8).
- **AI tools.** You may use AI assistants to understand concepts and error messages. You may not submit code written by an AI tool. Describe any use in the "Tools used" section.
- **Late work.** You lose 10% of the available marks for each day, for up to 3 days. After that the mark is zero (Student Handbook, section 5).
- **Extensions.** Send the Extension Request Form to the Student Services Office, Room A104, at least 48 hours before the deadline.

## Getting help

- **Office hours:** Dr. Amara Osei, Thursday 11:00–12:30, Room C214.
- **Peer tutoring:** Wednesday 16:00–18:00, Lab C3. No booking is needed.
- **Labs:** bring questions to your Week 8, 9 or 10 lab.

## A suggested plan

| Week | Aim for |
|---|---|
| 8 | `push_front`, `append` and `__len__`, with tests |
| 9 | `remove_first`, including every edge case |
| 10 | `reverse`, then tidy the code and finish the README |
