#!/usr/bin/env python3
"""Bind each conversation to its own persistent library. status/resolve never write.

First ask the learner for an absolute durable folder; select is that explicit
choice, not an automatic default. Configuration is anchored to the home folder,
never the current working directory. Existing tools may still use explicit --kb
for deliberate fixture/read-only/export work.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import secrets
import time
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import stat
import tempfile

RECORDS=('cards','errors','confusions','reviews','events','corrections','sources')
DIRECTORIES=('notes','fig','records','views','.index')
DOCUMENTS=('00-范围与规则.md','01-知识地图.md','progress.md')


class LocationError(ValueError):
    def __init__(self,code,message):
        super().__init__(message)
        self.code=code


def chat_scope(chat_id=None,required=True):
    value=chat_id
    if value is None:value=os.environ.get('STUDY_COACH_CHAT_ID') or os.environ.get('CODEX_THREAD_ID')
    if value is None:
        if not required:return None
        raise LocationError('chat_required','尚无本对话标识；请运行 new-chat 并仅在本聊天上下文保留返回键，之后每条命令传 --chat-id，不读取其他对话或旧全局库')
    if not isinstance(value,str) or not value.strip() or len(value)>2048 or '\0' in value:
        raise LocationError('invalid_chat_id','对话标识无效；请传稳定的非空会话键，不使用标题、学科或当前目录代替')
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def default_config_path(scope=None):
    scope=chat_scope() if scope is None else scope
    return Path.home()/'.config'/'study-coach'/'chats'/('chat-'+scope+'.json')


def legacy_config_path():
    return Path.home()/'.config'/'study-coach'/'location.json'


def add_chat_argument(parser):
    parser.add_argument('--chat-id',help='本对话稳定ID；省略时使用 STUDY_COACH_CHAT_ID 或 CODEX_THREAD_ID；TRAE 无宿主ID时先 new-chat 并逐命令传回')


@contextmanager
def selection_lock(root):
    # OS locks release on process exit/crash; no stale directory can block all
    # future conversations. The one-byte metadata file contains no chat ID.
    root.mkdir(parents=True,exist_ok=True)
    file=root/'.selection.lock'
    if file.is_symlink():raise LocationError('registry_unavailable','对话选择锁位置不可用')
    with file.open('a+b') as handle:
        if handle.seek(0,os.SEEK_END)==0:handle.write(b'0');handle.flush()
        deadline=time.monotonic()+5
        while True:
            try:
                handle.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic()>=deadline:raise LocationError('selection_busy','另一个选库操作仍在进行；暂不修改选择，请稍后重试')
                time.sleep(.05)
        try:yield
        finally:
            handle.seek(0)
            if os.name=='nt':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


def temporary_roots():
    """No tempfile.gettempdir(): even that getter probes disk on first use."""
    roots=[]
    for name in ('TEMP','TMP','TMPDIR'):
        value=os.environ.get(name)
        if value and Path(value).is_absolute(): roots.append(Path(value))
    if os.name=='nt':
        roots.extend([Path.home()/'AppData/Local/Temp',Path(os.environ.get('SystemRoot','C:/Windows'))/'Temp'])
    else:
        roots.extend(Path(value) for value in ('/tmp','/var/tmp','/private/tmp','/private/var/tmp'))
    return roots


def temporary_parts(path):
    return path.parts


def is_temporary(path):
    path=Path(path)
    parts=[]
    for part in temporary_parts(path):
        parts.extend(piece.rstrip(' .').casefold() for piece in re.split(r'[\\/]+',part) if piece)
    if any(part in ('temp','tmp') for part in parts): return True
    for index,part in enumerate(parts):
        if re.sub(r'[\s_.-]','',part) in ('trae','traecn'):
            if any(p in ('cache','caches','cacheddata','temp','tmp') for p in parts[index+1:]): return True
    for root in temporary_roots():
        try:
            if path.is_relative_to(root.resolve(strict=False)): return True
        except (OSError,RuntimeError): continue
    return False


def persistent_path(raw,label='学习库'):
    if '\0' in str(raw):raise LocationError('invalid_path',f'{label}路径含无效 NUL 字符')
    value=Path(os.path.expandvars(os.path.expanduser(str(raw))))
    if not value.is_absolute():
        raise LocationError('absolute_path_required',f'{label}必须使用用户确认的绝对路径，不能依赖当前目录：{raw}')
    try:
        # Check lexical and resolved forms: dot segments or symlinks must not
        # disguise a temp directory, nor make a temp alias look durable.
        if is_temporary(value):
            raise LocationError('temporary_location',f'{label}不能位于临时目录或 TRAE 缓存：{value}')
        resolved=value.resolve(strict=False)
        if is_temporary(resolved):
            raise LocationError('temporary_location',f'{label}的实际目标位于临时目录或 TRAE 缓存：{resolved}')
        return resolved
    except LocationError:
        raise
    except (OSError,RuntimeError,ValueError) as exc:
        raise LocationError('path_unavailable',f'{label}路径无法解析：{exc}') from exc


def inspect_library(kb,check_links=True):
    if not kb.is_dir():
        raise LocationError('library_missing',f'已选学习库不存在或不可用：{kb}；请恢复该目录或明确选择其他库，不会自动重建')
    if not os.access(kb,os.R_OK|os.W_OK|os.X_OK):
        raise LocationError('library_unavailable',f'已选学习库无读取/写入权限：{kb}')
    for name in DIRECTORIES+DOCUMENTS:
        item=kb/name
        if item.exists() or item.is_symlink(): persistent_path(item,f'学习库内的 {name}')
    if (kb/'.study-coach-initializing').exists():
        raise LocationError('initialization_incomplete','学习库初始化未完成；保留现有数据，先核对失败原因，不会继续当作正常库写入')
    records=kb/'records'
    if not records.is_dir() or not (any((records/f'{name}.jsonl').is_file() for name in RECORDS)
                                    or (kb/'notes').is_dir() or (kb/'progress.md').is_file()):
        raise LocationError('not_a_library',f'目录不是可识别的学习库：{kb}；新建请选空目录并使用 --create，普通非空目录请使用独立子目录')
    # Only inspect destinations these tools write. Do not traverse a personal
    # library or follow junctions; Windows 3.11 has no Path.is_junction().
    for name in RECORDS:
        item=records/f'{name}.jsonl'
        if item.exists() or item.is_symlink():persistent_path(item,'记录文件')
    for name in DIRECTORIES:
        item=kb/name
        if item.exists() and not item.is_dir():
            raise LocationError('library_unavailable',f'学习库子目录不可用：{item}')
    if check_links:
        for folder in (records,kb/'notes',kb/'notes/cards',kb/'views',kb/'.index'):
            if not folder.is_dir():continue
            persistent_path(folder,'写入目录')
            for item in folder.iterdir():
                info=item.lstat()
                if item.is_symlink() or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400):
                    persistent_path(item,'写入位置的链接')
    return kb


def _read_config(config,scope=None,legacy=False):
    if not config.exists(): return None
    try:
        data=json.loads(config.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or type(data.get('schema')) is not int or data.get('schema')!=(1 if legacy else 2) or data.get('kind')!='study-coach-library-selection' or not isinstance(data.get('kb'),str):
            raise ValueError('需要有效的 study-coach-library-selection 配置')
        identity=data.get('identity')
        if not isinstance(identity,dict) or set(identity)!= {'device','inode'} or any(type(v) is not int for v in identity.values()):
            raise ValueError('缺少有效的目录身份')
        if not Path(data['kb']).is_absolute() or '\0' in data['kb']:
            raise ValueError('kb 必须是有效绝对路径')
        datetime.fromisoformat(data['selected_at'])
        if not legacy:
            if data.get('scope')!=scope or not isinstance(data.get('bindings'),list) or any(not isinstance(v,str) or '\0' in v or not Path(v).is_absolute() for v in data['bindings']):
                raise ValueError('对话绑定无效')
        return data
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise LocationError('configuration_invalid',f'学习库配置不可读或格式损坏：{config}；请修复或明确重新选择，不会回退当前目录') from exc


def guard_boundary(raw,kb):
    target=Path(raw).expanduser().resolve()
    if not target.is_relative_to(kb):
        raise LocationError('path_outside_library','所请求的读写位置超出本对话学习库；未读取或写入，请核对参数')
    return target


def scoped_markdown_files(kb):
    files=[]
    for parent,dirs,names in os.walk(kb,followlinks=False):
        keep=[]
        for name in dirs:
            if name.startswith('.') or name=='views':continue
            item=Path(parent)/name
            guard_boundary(item,kb)
            info=item.lstat()
            if not item.is_symlink() and not (getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)):keep.append(name)
        dirs[:]=keep
        for name in names:
            if not name.endswith('.md') or name.startswith('.') or (Path(parent)==kb and name=='02-资料清单.md'):continue
            item=Path(parent)/name
            guard_boundary(item,kb)
            files.append(item)
    return sorted(files)


def inspect_scoped_library(kb,targets=False):
    # Check resolved destinations before reading a linked records directory.
    for name in DIRECTORIES+DOCUMENTS+('notes/cards','02-资料清单.md','.study-coach','.study-coach/anki-identity.json'):
        guard_boundary(kb/name,kb)
    if targets:
        for name in DIRECTORIES+('notes/cards',):
            folder=kb/name
            if folder.is_dir():
                for item in folder.iterdir():guard_boundary(item,kb)
    return inspect_library(kb,check_links=False)


def snapshot(config_path=None,chat_id=None):
    result={'state':'chat_required','kb':None,'config':None,'scope':None,'suggested_kb':None,
            'message':'尚无本对话标识；new-chat 可生成仅在本聊天重复传入的键，不读旧全局库'}
    try:
        scope=chat_scope(chat_id)
        config=default_config_path(scope) if config_path is None else Path(config_path)
        result.update(state='selection_required',scope=scope,config=str(config),message='本对话尚未选择持久学习库；先询问位置，仍可讲题但不读写学习记录')
        try:result['suggested_kb']=str(persistent_path(Path.home()/'Documents'/'StudyCoach'/('chat-'+scope),'建议路径'))
        except LocationError:pass
        config=persistent_path(config,'配置文件')
        result['config']=str(config)
        data=_read_config(config,scope)
        if data is None:return result
        kb=persistent_path(data['kb'])
        if not kb.is_dir():raise LocationError('library_missing','本对话已选库不可用；不会自动重建或读取其他库')
        if data['identity']!=_identity(kb):
            raise LocationError('library_replaced','本对话所选目录身份已变化；请确认原库或显式重选，不会在空目录继续写入')
        inspect_scoped_library(kb)
        result.update(state='ready',kb=str(kb),message='本对话已选学习库；其他对话不受本次选择影响')
    except (LocationError,OSError) as exc:
        code=getattr(exc,'code','path_unavailable')
        result.update(state='chat_required' if code=='chat_required' else 'unavailable',code=code,message=str(exc))
    return result


def resolve_library(config_path=None,chat_id=None):
    state=snapshot(config_path,chat_id)
    if state['state']!='ready':raise LocationError(state.get('code','selection_required'),state['message'])
    return Path(state['kb'])


def selected_or_explicit(raw,chat_id=None):
    scope=chat_scope(chat_id,required=False)
    if scope is None:
        if raw is None:raise LocationError('chat_required','请先明确本对话标识和学习库；不会使用上次对话或当前目录')
        return Path(raw).expanduser().resolve()
    kb=resolve_library(chat_id=chat_id)
    if raw is not None and Path(raw).expanduser().resolve()!=kb:
        raise LocationError('kb_conflict','显式 --kb 与本对话已选库冲突；未读取或写入，请先明确换库')
    inspect_scoped_library(kb,targets=True)
    return kb


def scoped_path(raw,kb,chat_id=None):
    return guard_boundary(raw,kb) if chat_scope(chat_id,required=False) is not None else Path(raw)


def _identity(kb):
    info=kb.stat()
    return {'device':info.st_dev,'inode':info.st_ino}


def _populate(kb,created=None):
    if not kb.exists():kb.mkdir()
    for name in DIRECTORIES:
        item=kb/name
        item.mkdir()
        if created is not None:created.append((item,_identity(item)))
    for name in [*(f'records/{name}.jsonl' for name in RECORDS),*DOCUMENTS]:
        item=kb/name
        item.touch(exist_ok=False)
        if created is not None:created.append((item,_identity(item)))


def _initialize(kb):
    if kb.exists():
        if not kb.is_dir() or any(kb.iterdir()):
            raise LocationError('directory_not_empty','新库目录已含内容；不会合并或覆盖，请使用独立空目录')
        marker=kb/'.study-coach-initializing'
        marker.touch(exist_ok=False)
        created=[]
        try:
            _populate(kb,created)
        except (OSError,ValueError):
            # Preserve the user's directory, ACLs and anything another writer
            # touched. Roll back only our own still-empty, unchanged entries.
            remaining=False
            for item,identity in reversed(created):
                try:
                    if item.is_symlink() or _identity(item)!=identity:
                        remaining=True
                    elif item.is_dir():item.rmdir()
                    elif item.stat().st_size==0:item.unlink()
                    else:remaining=True
                except OSError:remaining=True
            if not remaining:marker.unlink()
            raise
        marker.unlink()
        return
    # A previously absent destination can be committed by renaming a complete
    # sibling skeleton, with no partial library left on construction failure.
    kb.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.study-coach-init-',dir=kb.parent) as stage:
        prepared=Path(stage)/'library'
        _populate(prepared)
        prepared.rename(kb)


def _check_conflicts(config,kb,scope,share):
    for file in config.parent.glob('chat-*.json'):
        if file==config or not re.fullmatch(r'chat-[0-9a-f]{64}\.json',file.name):continue
        other_scope=file.stem[5:]
        try:data=_read_config(file,other_scope)
        except LocationError:
            raise LocationError('registry_unavailable','对话选择元数据不可用；请修复后重试，不自动回退其他库') from None
        for bound in data['bindings']:
            try:other=Path(bound).resolve()
            except (OSError,ValueError,RuntimeError):raise LocationError('registry_unavailable','对话选择元数据不可用；未读取或写入库内容') from None
            if other==kb:
                if not share:raise LocationError('library_in_use','该目录已被另一对话绑定；请选择独立目录，确认共享同一库时才加 --share')
            elif kb.is_relative_to(other) or other.is_relative_to(kb):
                raise LocationError('overlapping_library','学习库目录与已有对话库存在父子重叠；请选择独立目录。共享须明确选择同一个库')


def _write_config(config,data):
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=config.parent,prefix='.location-',suffix='.json',delete=False) as handle:
            temp=Path(handle.name)
            json.dump(data,handle,ensure_ascii=False,indent=2)
            handle.write('\n');handle.flush();os.fsync(handle.fileno())
        temp.replace(config)
    finally:
        if temp is not None and temp.exists():temp.unlink()


def select_library(raw,config_path=None,create=False,chat_id=None,share=False):
    scope=chat_scope(chat_id)
    config=persistent_path(default_config_path(scope) if config_path is None else config_path,'配置文件')
    kb=persistent_path(raw)
    if config.is_relative_to(kb):raise LocationError('configuration_overlaps_library','配置不能位于学习库内')
    previous=_read_config(config,scope)
    with selection_lock(config.parent):
        previous=_read_config(config,scope)
        _check_conflicts(config,kb,scope,share)
        if kb.exists():
            if not kb.is_dir():raise LocationError('not_a_directory','学习库位置必须是目录')
            if any(kb.iterdir()):
                if create:raise LocationError('library_exists_use_select','目录已有内容；这不是新库。明确接入已有学习库请去掉 --create，原数据不会覆盖')
                inspect_scoped_library(kb)
            elif not create:raise LocationError('empty_directory','空目录须明确使用 --create 初始化')
            else:_initialize(kb)
        elif create:_initialize(kb)
        else:raise LocationError('library_missing','该库不存在；新建须明确使用 --create')
        inspect_scoped_library(kb)
        bindings=list(previous['bindings']) if previous else []
        if str(kb) not in bindings:bindings.append(str(kb))
        data={'schema':2,'kind':'study-coach-library-selection','scope':scope,'kb':str(kb),
              'identity':_identity(kb),'bindings':bindings,'selected_at':datetime.now(timezone.utc).isoformat()}
        _write_config(config,data)
    return snapshot(config,chat_id)


def adopt_legacy(chat_id=None,confirm=False,share=False):
    chat_scope(chat_id)
    if not confirm:raise LocationError('confirmation_required','明确确认后才可接入 v5.7.8 全局旧库；请加 --confirm，旧配置保留')
    data=_read_config(persistent_path(legacy_config_path(),'旧配置'),legacy=True)
    if data is None:raise LocationError('legacy_missing','没有可接入的旧全局选择；请明确选择本对话持久目录')
    kb=persistent_path(data['kb'])
    if not kb.is_dir() or _identity(kb)!=data['identity']:
        raise LocationError('legacy_replaced','旧全局库缺失或目录身份已变化；请人工核对后明确选择，未自动接入')
    return select_library(data['kb'],chat_id=chat_id,share=share)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    for command in ('status','resolve','select','new-chat','adopt-legacy'):
        sub=commands.add_parser(command)
        sub.add_argument('--json',action='store_true')
        if command!='new-chat':add_chat_argument(sub)
        if command in ('select','adopt-legacy'):sub.add_argument('--share',action='store_true',help='用户明确同意与其他对话共享完全同一个库；不允许父子目录重叠')
        if command=='adopt-legacy':sub.add_argument('--confirm',action='store_true',help='用户已明确确认接入旧全局库，保留旧配置')
        if command=='select':
            sub.add_argument('path',help='已询问并确认的绝对持久目录；切换库也须明确选择')
            sub.add_argument('--create',action='store_true',help='新建空库或初始化已选空目录，不复制示例或覆盖内容')
    args=parser.parse_args(argv)
    try:
        if args.command=='new-chat':
            result={'state':'chat_key_created','chat_id':'chat_'+secrets.token_urlsafe(24),'message':'仅在本聊天上下文保留此键，之后每条命令显式传 --chat-id；不写任何配置或库'}
        elif args.command=='select':result=select_library(args.path,create=args.create,chat_id=args.chat_id,share=args.share)
        elif args.command=='adopt-legacy':result=adopt_legacy(args.chat_id,args.confirm,args.share)
        else:result=snapshot(chat_id=args.chat_id)
        code=0 if result['state'] in ('ready','chat_key_created') or (args.command=='status' and result['state'] in ('selection_required','chat_required')) else 2
    except (LocationError,OSError) as exc:
        result={'state':'unavailable','kb':None,'code':getattr(exc,'code','io_error'),'message':str(exc)}
        code=2
    if args.json:print(json.dumps(result,ensure_ascii=False))
    elif args.command=='resolve' and code==0:print(result['kb'])
    else:
        print(result['message'])
        if result.get('chat_id'):print(result['chat_id'])
        if result.get('kb'):print('当前库：'+result['kb'])
        elif result.get('suggested_kb'):print('建议（仅供选择，不自动创建）：'+result['suggested_kb'])
    return code


if __name__=='__main__':
    try:sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError,ValueError):pass
    raise SystemExit(main())
