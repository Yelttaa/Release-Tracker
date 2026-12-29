"""Réception d'un fichier V7 dans un fichier neuf, reprise par plage et contrôle final obligatoire."""
from http.client import IncompleteRead
import os
import hashlib
import time
from urllib.error import HTTPError, URLError


def receive(api, url, reference, total, path, tick, progress, remember, throttle=None, streamed=None):
    # Le descripteur reste ouvert pendant les reprises. Ne jamais rouvrir ni tronquer un fichier tiers.
    received = 0
    sha=hashlib.sha256()
    with path.open("xb") as file:
        remember(path)
        since, last = time.monotonic(), 0
        for attempt in range(3):
            tick()
            try:
                stream = api.stream(url, received) if received else api.stream(url)
                with stream:
                    if received:
                        expected = f"bytes {received}-{total-1}/{total}"
                        if stream.status != 206 or stream.headers.get("Content-Range") != expected:
                            raise ValueError("Reprise non confirmée")
                    elif stream.status != 200:
                        raise ValueError("Réponse incomplète")
                    while received < total:
                        tick()
                        block = stream.read(min(131072, total-received+1))
                        if not block:
                            raise IncompleteRead(b"")
                        if received + len(block) > total:
                            raise ValueError("Fichier trop grand")
                        if throttle:throttle(len(block))
                        file.write(block)
                        sha.update(block)
                        received += len(block)
                        elapsed = time.monotonic()-since
                        if elapsed >= .4:
                            progress(received, (received-last)/elapsed)
                            since, last = time.monotonic(), received
                    if stream.read(1):
                        raise ValueError("Taille inattendue")
                file.flush()
                os.fsync(file.fileno())
                if streamed is not None:streamed.append(sha.hexdigest())
                return received
            except HTTPError:
                # Ne pas réessayer un refus, y compris les limites de requêtes.
                raise
            except (IncompleteRead, ConnectionError, URLError, TimeoutError):
                if attempt == 2 or received == total or (received and not reference):
                    raise
                progress(received, 0)
                for _ in range(10 * (attempt+1)):
                    tick()
                    time.sleep(.1)
                since, last = time.monotonic(), received


def windows_reader(extension):
    """Libarchive de Windows, uniquement si toutes les fonctions sûres sont disponibles."""
    if os.name!="nt" or extension not in ("rar","7z"):
        return None
    import ctypes as c
    try:
        # LOAD_LIBRARY_SEARCH_SYSTEM32 évite toute recherche dans le dossier du téléchargement.
        lib=c.CDLL("archiveint.dll",winmode=0x800)
        ptr=c.c_void_p
        def bind(name,result,*args):
            method=getattr(lib,"archive_"+name)
            method.restype=result
            method.argtypes=list(args)
        bind("read_new",ptr)
        for key in ("free","close","support_filter_none","has_encrypted_entries"):
            bind("read_"+key,c.c_int,ptr)
        for fmt in (["7zip"] if extension=="7z" else ["rar","rar5"]):
            bind("read_support_format_"+fmt,c.c_int,ptr)
        bind("read_open_filename_w",c.c_int,ptr,c.c_wchar_p,c.c_size_t)
        bind("read_next_header",c.c_int,ptr,c.POINTER(ptr))
        bind("read_data",c.c_ssize_t,ptr,ptr,c.c_size_t)
        for field in ("filetype","size_is_set","is_encrypted"):
            bind("entry_"+field,c.c_int,ptr)
        bind("entry_size",c.c_int64,ptr)
        bind("entry_pathname_w",c.c_wchar_p,ptr)
        for field in ("symlink","hardlink","symlink_w","hardlink_w"):
            bind("entry_"+field,ptr,ptr)
        return lib
    except (OSError,AttributeError):
        return None


def unpack_native(lib,path,extension,target,tick,progress,prepare,*,preserve_layout=False):
    """Lecture en flux. Windows ne reçoit aucun chemin de sortie de l’archive."""
    import ctypes as c
    from contextlib import nullcontext
    from pathlib import Path
    import tempfile
    import archives65 as az

    def check(condition):
        if not condition:raise az.Unsafe("Archive invalide ou non prise en charge")

    size=az.stamp(path)[2]
    parent=az.safe_path(path.parent)
    limit=min(az.LIMIT,max(1048576,size*250))
    handle=lib.archive_read_new()
    check(handle)
    with tempfile.TemporaryDirectory(prefix=".rt-",dir=parent) as tmp:
        stage=az.safe_path(Path(tmp)/"contenu")
        entries,hashes=[],{}
        total=0
        try:
            check(lib.archive_read_support_filter_none(handle)==0)
            for fmt in (["7zip"] if extension=="7z" else ["rar","rar5"]):
                check(getattr(lib,"archive_read_support_format_"+fmt)(handle)==0)
            check(lib.archive_read_open_filename_w(handle,str(path),az.BLOCK)==0)
            entry=c.c_void_p()
            buf=c.create_string_buffer(az.BLOCK)
            while True:
                tick()
                status=lib.archive_read_next_header(handle,c.byref(entry))
                if status==1:break
                check(status==0 and entry.value and len(entries)<az.COUNT)
                kind=lib.archive_entry_filetype(entry)
                directory=kind==0o040000
                check(directory or kind==0o100000)
                check(not any(getattr(lib,"archive_entry_"+k)(entry) for k in
                              ("symlink","hardlink","symlink_w","hardlink_w")))
                check(not lib.archive_entry_is_encrypted(entry) and lib.archive_entry_size_is_set(entry))
                length=lib.archive_entry_size(entry)
                check(0<=length<=limit-total and (not directory or length==0))
                name=lib.archive_entry_pathname_w(entry)
                check(name and len(name)<=800)
                name=name.removesuffix("/") if directory else name
                parts=tuple(az.component(part) for part in name.split("/"))
                key=tuple(part.casefold() for part in parts)
                check(len(parts)<=32 and key not in hashes)
                hashes[key]=directory
                check(not any(hashes.get(key[:n]) is False for n in range(1,len(key))))
                total+=length
                entries.append((parts,directory))
                output=None
                if target is not None:
                    az.free_space(parent,length+4096)
                    dest=az.safe_path(stage.joinpath(*parts))
                    (dest if directory else dest.parent).mkdir(parents=True,exist_ok=True)
                    az.safe_path(dest)
                    if not directory:output=dest.open("xb")
                read=0
                digest=hashlib.sha256()
                with output or nullcontext() as file:
                    while True:
                        tick()
                        count=lib.archive_read_data(handle,buf,len(buf))
                        if count==0:break
                        check(0<count<=min(length-read,len(buf)))
                        block=buf.raw[:count]
                        if file:file.write(block)
                        digest.update(block)
                        read+=count
                        progress(total-length+read)
                check(read==length)
                if not directory:
                    if output is not None:
                        Path(str(dest)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
                    entries[-1]=(parts,digest.hexdigest())
            check(lib.archive_read_has_encrypted_entries(handle)<=0)
            check(lib.archive_read_close(handle)==0)
        finally:
            lib.archive_read_free(handle)
        count=sum(info is not True for _,info in entries)
        check(count>0)
        if target is None:return
        wrapper=(not preserve_layout and len({parts[0] for parts,_ in entries})==1
                 and all(info is True or len(parts)>1 for parts,info in entries))
        rows=set()
        for parts,info in entries:
            rel=Path(*parts[int(wrapper):])
            if not rel.parts:continue
            for parent in rel.parents:
                if parent.parts:rows.add((parent.as_posix()+"/",""))
            rows.add((rel.as_posix()+"/","") if info is True else (rel.as_posix(),info))
        folder=stage/entries[0][0][0] if wrapper else stage
        proof=az.manifest(rows)
        check(az.fingerprint(folder,tick)==proof)
        prepare(proof,count)
        tick()
        check(not az.safe_path(target).exists())
        folder.rename(target)
        return proof,count
