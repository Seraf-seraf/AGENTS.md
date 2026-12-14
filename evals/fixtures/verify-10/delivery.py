def drain(queue, clock, send):
    sent = 0
    for item in list(queue):
        key, deadline = item
        if clock() < deadline:
            continue
        send(key)
        queue.remove(item)
        sent += 1
    return sent
