out: everyone/cs102_lecture06_stacks_queues.pdf
masthead: CS102 Data Structures | Lecture 6 · Week 6
title: Lecture 6: Stacks and Queues
meta: Lecturer: Dr. Amara Osei · Monday and Thursday of Week 6

## Learning outcomes

By the end of this lecture you should be able to:

1. Explain last in, first out (LIFO) and first in, first out (FIFO).
2. Implement a stack and a queue in Python with O(1) operations.
3. Use a stack to check that brackets match.
4. Explain why a queue built from two stacks has an amortised cost of O(1).
5. Choose the right structure for a problem, and justify the choice.

## 1. Two ways to wait in line

A **stack** works like a pile of plates. You add to the top and take from the top, so the last item in is the first one out (**LIFO**).

A **queue** works like the line at a counter. You join at the back and leave from the front, so the first item in is the first one out (**FIFO**).

Both are simple on purpose. They allow fewer operations than a list, which makes programs easier to reason about.

## 2. Stacks

| Operation | What it does |
|---|---|
| `push(x)` | Put x on top |
| `pop()` | Remove the top item and return it |
| `peek()` | Look at the top item without removing it |
| `is_empty()` | True when there is nothing on the stack |

A Python list already makes a good stack, because adding and removing at the end are both O(1):

```
class Stack:
    def __init__(self):
        self.items = []

    def push(self, x):
        self.items.append(x)

    def pop(self):
        if not self.items:
            raise IndexError("pop from an empty stack")
        return self.items.pop()

    def peek(self):
        if not self.items:
            raise IndexError("peek at an empty stack")
        return self.items[-1]

    def is_empty(self):
        return not self.items
```

A singly linked list works equally well if you push and pop at the **head**. Using the tail would be a mistake: removing the last node of a singly linked list is O(n).

### 2.1 Matching brackets

Editors use a stack to check brackets. Go through the text one character at a time. Put each opening bracket on the stack. For each closing bracket, take the top item off and check that the two belong together. The brackets match if every check succeeds and the stack is empty at the end.

```
def brackets_match(text):
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = Stack()
    for ch in text:
        if ch in "([{":
            stack.push(ch)
        elif ch in pairs:
            if stack.is_empty() or stack.pop() != pairs[ch]:
                return False
    return stack.is_empty()
```

> The last line matters. Without it, "((" would be accepted, because nothing went wrong but two brackets were never closed.

### 2.2 Where stacks are used

- The **call stack** from Lecture 4 is a stack of function calls.
- **Undo** in an editor takes back the most recent action first.
- The **Back** button in a browser returns to the page you visited last.

## 3. Queues

| Operation | What it does |
|---|---|
| `enqueue(x)` | Add x at the back |
| `dequeue()` | Remove the item at the front and return it |
| `is_empty()` | True when nobody is waiting |

A Python list makes a **poor** queue. `pop(0)` removes the first item, but every other item then moves one place, which is O(n). In real programs use `collections.deque`, which adds and removes at both ends in O(1):

```
from collections import deque

line = deque()
line.append("Ana")
line.append("Ben")
first = line.popleft()    # "Ana"
```

### 3.1 A circular buffer

A queue can live in a fixed block of memory. Keep the position of the front and the number of items. The back is at `(front + size) % capacity`, so positions wrap round to the start when they reach the end:

```
class CircularQueue:
    def __init__(self, capacity):
        self.slots = [None] * capacity
        self.front = 0
        self.size = 0

    def enqueue(self, x):
        if self.size == len(self.slots):
            raise OverflowError("the queue is full")
        back = (self.front + self.size) % len(self.slots)
        self.slots[back] = x
        self.size += 1

    def dequeue(self):
        if self.size == 0:
            raise IndexError("the queue is empty")
        x = self.slots[self.front]
        self.front = (self.front + 1) % len(self.slots)
        self.size -= 1
        return x
```

Nothing ever moves, so both operations are O(1). Audio players and network cards use this design.

### 3.2 A queue from two stacks

Use one stack for arrivals and one for departures. New items go onto the arrivals stack. To remove an item, take it from the departures stack. If that stack is empty, first move everything across, which reverses the order and puts the oldest item on top.

Moving can take n steps, so a single removal is O(n) in the worst case. But each item is moved only **once** in its life. Spread over all the operations, the cost is O(1) for each: this is the **amortised** cost from Lecture 2.

### 3.3 Where queues are used

- A **printer** prints jobs in the order they arrive.
- A **web server** answers waiting requests in turn.
- **Breadth-first search** explores a graph level by level, using a queue (Week 11).

## 4. Choosing between them

| Situation | Use | Why |
|---|---|---|
| Undo the latest change | Stack | The newest item comes first |
| Serve customers fairly | Queue | The oldest item comes first |
| Reverse a sequence | Stack | Items come out in the opposite order |
| Add and remove at both ends | `deque` | O(1) at both ends |

## 5. Common mistakes

- **Popping without checking.** Decide what an empty stack or queue should do, and test it.
- **Using `pop(0)` in a loop.** Removing n items this way costs O(n²) in total.
- **Mixing up the ends of a linked list.** For a queue, add at the tail and remove at the head.
- **Moving items too early in a two-stack queue.** Move them only when the departures stack is empty, or the order breaks.

## 6. Summary

Stacks give you the newest item first, and queues the oldest. Both can do every operation in O(1) if you pick the right end or the right structure underneath.

## 7. Practice questions (not assessed)

1. Show the stack after push(4), push(7), pop(), push(2), push(9), pop().
2. Trace `brackets_match("{[()]}")`, writing the stack after each character.
3. Why does a circular buffer need the size as well as the front position?
4. Which structure would you use for songs in a playlist that must play in the order added? Explain.

**Next:** Week 7 is assessment week, with no lectures. The midterm covers Weeks 1 to 6. Lecture 8 introduces hash tables.
