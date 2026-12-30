# P0 Online-Learning Write Permission Fix

Date: 2026-12-27 (Asia/Tehran)
Status: fixed and verified at the filesystem-permission layer; live trade-write confirmation is a follow-up.

## Root cause

`crypto-signal-signal-ml-1` runs as `uid=100(app) gid=101(app)`. The online samples
directory/file were owned by host uid 1000 with mode `755`/`644`, so the container
user had no write permission and `record_trade_outcome` raised `PermissionError`.

## Mount mapping

From `docker inspect crypto-signal-signal-ml-1 --format '{{json .Mounts}}'`:

- Host: `/home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online`
- Container: `/app/artifacts/online` (`Mode: rw`, `RW: true`)

Other mounts under `/app/artifacts`, `/app/artifacts_5m`, and `/app/src` are read-only
and were not changed.

## Before evidence

Container identity:

```
$ docker exec crypto-signal-signal-ml-1 id
uid=100(app) gid=101(app) groups=101(app)
```

Host permissions:

```
$ ls -ldn /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
drwxr-xr-x 2 1000 1000 4096 Nov 30 15:20 /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online

$ ls -ln /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
-rw-r--r-- 1 1000 1000 35932 Nov 30 15:20 trade_samples.jsonl
```

Writability probes before the fix:

```
$ docker exec crypto-signal-signal-ml-1 sh -c 'test -w /app/artifacts/online/trade_samples.jsonl; echo exit=$?'
exit=1

$ docker exec crypto-signal-signal-ml-1 sh -c 'test -w /app/artifacts/online; echo dir_exit=$?'
dir_exit=1
```

PermissionError count in container logs before the change:

```
$ docker logs crypto-signal-signal-ml-1 2>&1 | grep -c PermissionError
86
```

## Fix applied (least-privilege POSIX ACLs)

`setfacl` was available at `/usr/sbin/setfacl`, so ACLs were used instead of
changing ownership or broad `chmod`. This grants uid 100 write access while the
host user (`sudoix`, uid 1000) remains owner with full access.

```
setfacl -m u:100:rw /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online/trade_samples.jsonl
setfacl -m u:100:rwx /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
setfacl -d -m u:100:rwX /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
```

Note: `rwX` in the default ACL ensures new files created by uid 100 are writable.

## After evidence

Host permissions after the fix (ACL entries shown by `+`):

```
$ ls -ln /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
-rw-rw-r--+ 1 1000 1000 35932 Nov 30 15:20 trade_samples.jsonl

$ getfacl -p .../online/trade_samples.jsonl
# owner: sudoix
# group: sudoix
user::rw-
user:100:rw-
group::r--
mask::rw-
other::r--

$ getfacl -p .../online
# owner: sudoix
# group: sudoix
user::rwx
user:100:rwx
group::r-x
mask::rwx
other::r-x
default:user::rwx
default:user:100:rwx
default:group::r-x
default:mask::rwx
default:other::r-x
```

Host owner retainment:

```
$ stat -c '%U %G %a' .../online/trade_samples.jsonl
sudoix sudoix 664
HOST_READABLE
HOST_WRITABLE
```

Container-user verification:

```
$ docker exec crypto-signal-signal-ml-1 sh -c 'test -w /app/artifacts/online/trade_samples.jsonl && echo FILE_WRITABLE'
FILE_WRITABLE

$ docker exec crypto-signal-signal-ml-1 sh -c 'test -w /app/artifacts/online && echo DIR_WRITABLE_TEST'
DIR_WRITABLE_TEST

$ docker exec crypto-signal-signal-ml-1 sh -c 'touch /app/artifacts/online/.perm_probe && rm /app/artifacts/online/.perm_probe && echo DIR_WRITABLE'
DIR_WRITABLE

$ docker exec crypto-signal-signal-ml-1 sh -c 'touch /app/artifacts/online/.default_probe && ls -ln /app/artifacts/online/.default_probe && rm /app/artifacts/online/.default_probe'
-rw-rw-r--+ 1 100 101 0 Dec 27 16:56 /app/artifacts/online/.default_probe
```

## Log check after the fix

Monitored for 180 seconds after the permission change:

```
before=86
after=86
delta=0
2026-12-27T16:59:43+03:30
```

No new `PermissionError` lines appeared in that window. The sample file mtime
remained `Nov 30 15:20` because no trade had closed in the window.

## Rollback

Remove only the ACL entries:

```
setfacl -x u:100 /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online/trade_samples.jsonl
setfacl -x u:100 /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
setfacl -d -x u:100 /home/sudoix/Desktop/project/crypto-signal/src/signal-ml/artifacts/online
```

If `setfacl` rollback is unavailable, restore modes/ownership:

```
chmod 644 .../artifacts/online/trade_samples.jsonl
chmod 755 .../artifacts/online
```

## Remaining follow-up

- Confirm with the orchestrator that a real freshly-closed sandbox trade causes
  `record_trade_outcome` to append to `trade_samples.jsonl` with no new
  `PermissionError` line (and that the file grows/modifies).
- ACLs are stored on the host filesystem; if the bind-mount directory is recreated
  or replaced by a deploy/image rebuild, reapply the `setfacl` commands.
- No code, compose files, container users, or running containers were restarted
  or modified.
