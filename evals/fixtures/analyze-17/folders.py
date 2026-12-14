def read(user, folder):
    if user.space != folder.space:
        raise PermissionError
    if user.id != folder.owner and user.id not in folder.readers:
        raise PermissionError
    return folder.content
