def reserve(deadline, clock, lock, write):
    now = clock()
    with lock:
        if now >= deadline:
            return False
        write()
        return True
