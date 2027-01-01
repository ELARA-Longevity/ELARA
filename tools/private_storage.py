"""Offline review storage checks. Never change permissions on existing data."""
import os
import stat


def private(path):
    info = path.lstat()
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return False
    if os.name != "nt":
        return info.st_mode & 0o077 == 0
    if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    return _windows_private(str(path))


def _windows_private(name):
    """Accept only the process user, LocalSystem and built-in administrators.

    Unknown access entries, unavailable security information and null DACLs
    all fail closed. Windows mode bits cannot express these permissions.
    """
    import ctypes as c

    api = c.WinDLL("advapi32")
    ptr = c.c_void_p
    ref = c.byref
    size = c.c_ulong()
    # TokenUser on the current process token (GetCurrentProcessToken).
    token = ptr(-4)
    api.GetTokenInformation(token, 1, None, 0, ref(size))
    if not size.value:
        return False
    user = c.create_string_buffer(size.value)
    if not api.GetTokenInformation(token, 1, user, len(user), ref(size)):
        return False
    sid = ptr.from_buffer(user)

    def trusted(candidate):
        return bool(api.EqualSid(candidate, sid)
                    or api.IsWellKnownSid(candidate, 22)  # WinLocalSystemSid
                    or api.IsWellKnownSid(candidate, 26))  # WinBuiltinAdministratorsSid

    # OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    size = c.c_ulong()
    api.GetFileSecurityW(name, 5, None, 0, ref(size))
    if not size.value:
        return False
    descriptor = c.create_string_buffer(size.value)
    if not api.GetFileSecurityW(name, 5, descriptor, len(descriptor), ref(size)):
        return False
    owner, acl = ptr(), ptr()
    present, defaulted = c.c_int(), c.c_int()
    if not api.GetSecurityDescriptorOwner(descriptor, ref(owner), ref(defaulted)):
        return False
    if not owner or not trusted(owner):
        return False
    if not api.GetSecurityDescriptorDacl(descriptor, ref(present), ref(acl), ref(defaulted)):
        return False
    if not present or not acl or not api.IsValidAcl(acl):
        return False
    # ACL.AceCount follows the two revision bytes and the WORD size.
    count = c.c_ushort.from_address(acl.value + 4).value
    # OWNER RIGHTS (S-1-3-4) is safe only after validating the actual owner.
    owner_rights = c.create_string_buffer(bytes.fromhex("010100000000000304000000"))
    for i in range(count):
        ace = ptr()
        if not api.GetAce(acl, i, ref(ace)):
            return False
        # Only standard ACCESS_ALLOWED_ACE, SID follows header and mask.
        if c.c_ubyte.from_address(ace.value).value != 0:
            return False
        principal = ptr(ace.value + 8)
        if not (trusted(principal) or api.EqualSid(principal, owner_rights)):
            return False
    return count > 0
