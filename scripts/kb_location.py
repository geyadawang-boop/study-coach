#!/usr/bin/env python3
"""Select a persistent learning library. status/resolve never create any files.

First ask the learner for an absolute durable folder; select is that explicit
choice, not an automatic default. Configuration is anchored to the home folder,
never the current working directory. Existing tools may still use explicit --kb
for deliberate fixture/read-only/export work.
"""
from __future__ import annotations

import argparse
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


def default_config_path():
    return Path.home()/'.config'/'study-coach'/'location.json'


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


def inspect_library(kb):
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
    for folder in (records,kb/'notes',kb/'notes/cards',kb/'views',kb/'.index'):
        if not folder.is_dir():continue
        persistent_path(folder,'写入目录')
        for item in folder.iterdir():
            info=item.lstat()
            if item.is_symlink() or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400):
                persistent_path(item,'写入位置的链接')
    return kb


def _read_config(config):
    if not config.exists(): return None
    try:
        data=json.loads(config.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or type(data.get('schema')) is not int or data.get('schema')!=1 or data.get('kind')!='study-coach-library-selection' or not isinstance(data.get('kb'),str):
            raise ValueError('需要有效的 study-coach-library-selection 配置')
        identity=data.get('identity')
        if not isinstance(identity,dict) or set(identity)!= {'device','inode'} or any(type(v) is not int for v in identity.values()):
            raise ValueError('缺少有效的目录身份')
        if not Path(data['kb']).is_absolute() or '\0' in data['kb']:
            raise ValueError('kb 必须是有效绝对路径')
        datetime.fromisoformat(data['selected_at'])
        return data
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise LocationError('configuration_invalid',f'学习库配置不可读或格式损坏：{config}；请修复或明确重新选择，不会回退当前目录') from exc


def snapshot(config_path=None):
    config=default_config_path() if config_path is None else Path(config_path)
    result={'state':'selection_required','kb':None,'config':str(config),
            'suggested_kb':None,
            'message':'首次使用请询问学习库的持久目录；尚未选择，不写学习记录，仍可讲题'}
    try:
        try:result['suggested_kb']=str(persistent_path(Path.home()/'Documents'/'StudyCoach'/'学习库','建议路径'))
        except LocationError:pass
        config=persistent_path(config,'配置文件')
        result['config']=str(config)
        data=_read_config(config)
        if data is None:return result
        result['kb']=data['kb']
        kb=inspect_library(persistent_path(data['kb']))
        identity=data.get('identity')
        if identity and identity!=_identity(kb):
            raise LocationError('library_replaced','所选路径的目录身份已变化；请确认原库或显式重新选择，不会在空目录继续写入')
        result.update(state='ready',kb=str(kb),message='当前已选学习库；更换学科前先确认是否换库')
    except (LocationError,OSError) as exc:
        code=exc.code if isinstance(exc,LocationError) else 'path_unavailable'
        result.update(state='unavailable',code=code,message=str(exc))
    return result


def resolve_library(config_path=None):
    state=snapshot(config_path)
    if state['state']!='ready':
        raise LocationError(state.get('code','selection_required'),state['message'])
    return Path(state['kb'])


def selected_or_explicit(raw):
    # Explicit paths retain compatibility with fixtures and deliberate tools.
    # Interactive teaching must pass the absolute path obtained from resolve.
    return Path(raw).expanduser().resolve() if raw is not None else resolve_library()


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


def select_library(raw,config_path=None,create=False):
    # No library/config writes until both destinations and all link targets pass.
    config=persistent_path(default_config_path() if config_path is None else config_path,'配置文件')
    kb=persistent_path(raw)
    if config.is_relative_to(kb):
        raise LocationError('configuration_overlaps_library','配置文件不能位于学习库内，防止覆盖学习数据')
    _read_config(config)  # Never overwrite an unrelated or corrupted file.
    if kb.exists():
        if not kb.is_dir():raise LocationError('not_a_directory','学习库位置必须是目录')
        if any(kb.iterdir()):inspect_library(kb)
        elif not create:raise LocationError('empty_directory','空目录须明确使用 --create 初始化')
        else:_initialize(kb)
    elif create:_initialize(kb)
    else:raise LocationError('library_missing','该学习库不存在；新建须明确使用 --create')
    inspect_library(kb)
    data={'schema':1,'kind':'study-coach-library-selection','kb':str(kb),'identity':_identity(kb),
          'selected_at':datetime.now(timezone.utc).isoformat()}
    config.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=config.parent,prefix='.location-',suffix='.json',delete=False) as handle:
            temp=Path(handle.name)
            json.dump(data,handle,ensure_ascii=False,indent=2)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(config)
    finally:
        if temp is not None and temp.exists():temp.unlink()
    return snapshot(config)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    for command in ('status','resolve','select'):
        sub=commands.add_parser(command)
        sub.add_argument('--json',action='store_true')
        if command=='select':
            sub.add_argument('path',help='已询问并确认的绝对持久目录；切换库也须明确选择')
            sub.add_argument('--create',action='store_true',help='新建空库或初始化已选空目录，不复制示例或覆盖内容')
    args=parser.parse_args(argv)
    try:
        if args.command=='select':result=select_library(args.path,create=args.create)
        else:result=snapshot()
        code=0 if result['state']=='ready' or (args.command=='status' and result['state']=='selection_required') else 2
    except (LocationError,OSError) as exc:
        result={'state':'unavailable','kb':None,'code':getattr(exc,'code','io_error'),'message':str(exc)}
        code=2
    if args.json:print(json.dumps(result,ensure_ascii=False))
    elif args.command=='resolve' and code==0:print(result['kb'])
    else:
        print(result['message'])
        if result.get('kb'):print('当前库：'+result['kb'])
        elif result.get('suggested_kb'):print('建议（仅供选择，不自动创建）：'+result['suggested_kb'])
    return code


if __name__=='__main__':
    try:sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError,ValueError):pass
    raise SystemExit(main())
