"""Platform-specific file protection, locking, and write durability."""
import contextlib
import errno
import os
import stat

WINDOWS = os.name == "nt"


def is_link(path):
    """Reject symlinks and Windows reparse points, including junctions."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


class WindowsSecurity:
    def __init__(self):
        try:
            import win32api
            import win32con
            import win32security
            import ntsecuritycon
            import pywintypes
        except ImportError:
            raise ValueError("Windows file protection requires pywin32. Install requirements.txt first.") from None
        self.api = win32security
        self.error = pywintypes.error
        self.full_access = ntsecuritycon.FILE_ALL_ACCESS
        token = self.call(win32security.OpenProcessToken, win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
        try:
            self.sid = self.call(win32security.GetTokenInformation, token, win32security.TokenUser)[0]
        finally:
            token.Close()

    def call(self, function, *args):
        try:
            return function(*args)
        except self.error:
            raise OSError("Windows file security failed; no insecure permission fallback is available.") from None

    def descriptor(self, path):
        if is_link(path):
            raise ValueError(f"Windows file protection refuses a symlink or reparse point: {path}")
        descriptor = self.call(self.api.GetNamedSecurityInfo, str(path), self.api.SE_FILE_OBJECT,
                               self.api.OWNER_SECURITY_INFORMATION | self.api.DACL_SECURITY_INFORMATION)
        if descriptor.GetSecurityDescriptorOwner() != self.sid:
            raise ValueError(f"The Windows configuration/recovery path must belong to the current user: {path}")
        return descriptor

    def set_dacl(self, path, dacl, protected):
        flag = self.api.PROTECTED_DACL_SECURITY_INFORMATION if protected else self.api.UNPROTECTED_DACL_SECURITY_INFORMATION
        self.call(self.api.SetNamedSecurityInfo, str(path), self.api.SE_FILE_OBJECT,
                  self.api.DACL_SECURITY_INFORMATION | flag, None, None, dacl, None)

    def protect(self, path, directory=False):
        self.descriptor(path)
        acl = self.api.ACL()
        inherit = self.api.OBJECT_INHERIT_ACE | self.api.CONTAINER_INHERIT_ACE if directory else 0
        acl.AddAccessAllowedAceEx(self.api.ACL_REVISION, inherit, self.full_access, self.sid)
        self.set_dacl(path, acl, True)
        actual = self.descriptor(path)
        actual_acl = actual.GetSecurityDescriptorDacl()
        if (not actual.GetSecurityDescriptorControl()[0] & self.api.SE_DACL_PROTECTED
                or actual_acl is None or actual_acl.GetAceCount() != 1
                or actual_acl.GetAce(0) != acl.GetAce(0)):
            raise OSError("The filesystem did not enforce a private Windows ACL.")

    def preserve(self, source, destination):
        descriptor = self.descriptor(source)
        dacl = descriptor.GetSecurityDescriptorDacl()
        protected = bool(descriptor.GetSecurityDescriptorControl()[0] & self.api.SE_DACL_PROTECTED)
        expected = None if dacl is None else [dacl.GetAce(index) for index in range(dacl.GetAceCount())]
        # Preserve the existing access policy, including its inheritance setting.
        self.set_dacl(destination, dacl, protected)
        actual = self.descriptor(destination)
        actual_dacl = actual.GetSecurityDescriptorDacl()
        actual_aces = None if actual_dacl is None else [actual_dacl.GetAce(index) for index in range(actual_dacl.GetAceCount())]
        if (actual_aces != expected
                or bool(actual.GetSecurityDescriptorControl()[0] & self.api.SE_DACL_PROTECTED) != protected):
            raise OSError("The filesystem did not preserve the existing Windows access policy.")


def private_directory(path):
    if is_link(path):
        raise ValueError("The recovery directory must not be a symlink or reparse point.")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if WINDOWS:
        WindowsSecurity().protect(path, directory=True)
    else:
        if path.stat().st_uid != os.getuid():
            raise ValueError("The recovery directory must belong to the current user.")
        path.chmod(0o700)


def protect_file(fd, path, mode):
    if WINDOWS:
        WindowsSecurity().protect(path)
    else:
        os.fchmod(fd, mode)


def prepare_replacement(temporary, target, mode):
    if WINDOWS:
        if is_link(target):
            raise ValueError(f"Refusing a symlink or reparse point: {target}")
        if target.exists():
            WindowsSecurity().preserve(target, temporary)
        # Windows chmod represents the read-only attribute, not POSIX access bits.
        os.chmod(temporary, mode)


def check_target(path):
    if WINDOWS and path.exists():
        WindowsSecurity().descriptor(path)


def remove_temporary(path):
    if WINDOWS:
        os.chmod(path, 0o600)
    path.unlink()


def sync_directory(path):
    if WINDOWS:
        # File contents are fsynced before replacement; directory fsync is Unix-only.
        return
    directory = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


@contextlib.contextmanager
def install_lock(path):
    if is_link(path):
        raise ValueError("The installation lock must not be a symlink or reparse point.")
    flags = os.O_CREAT | os.O_RDWR
    flags |= getattr(os, "O_BINARY", 0) if WINDOWS else os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        protect_file(fd, path, 0o600)
        if WINDOWS:
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            acquire = lambda: msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(fd, fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise ValueError("Another configuration operation is running for this home directory.") from None
            raise
        try:
            yield
        finally:
            if WINDOWS:
                os.lseek(fd, 0, os.SEEK_SET)
            release()
    finally:
        os.close(fd)
