"""Independent Python equivalents; same inputs as the Fairbear and C programs."""
import sys


def numbers(n):
    x = 42
    for i in range(1, n + 1):
        x = (x * 31 + i) % 1000003
    print(x)


def lists(n):
    xs = []
    for i in range(1, n + 1):
        xs.append(i)
    total = 0
    for x in xs:
        total += x
    print(total)


def structures(n):
    class Point:
        x, y = 1, 2
    p = Point()
    for i in range(1, n + 1):
        p.x += i
        p.y += p.x % 97
    print(p.x, p.y)


def dictionaries(n):
    counts = dict.fromkeys(range(4096), 0)
    for i in range(1, n + 1):
        counts[i % 4096] += i
    total = 0
    for k in counts:
        total += counts[k] % 997
    print(total)


def text(n):
    s = ''
    for _ in range(n):
        s += 'Fairbear'
    print(len(s.replace('a', '')))


if __name__ == '__main__':
    cases = (numbers, lists, structures, dictionaries, text)
    {fn.__name__: fn for fn in cases}[sys.argv[1]](int(sys.argv[2]))
