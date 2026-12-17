from pathlib import Path
import shutil,os
root=Path.cwd()/'声屿工作台'
base=Path('声屿开发/验收11').resolve()
dest=base/'模拟安装'
dest.mkdir(exist_ok=True)
for name in ('runtime','tools','models'):
 if not (dest/name).exists():shutil.copytree(root/name,dest/name,copy_function=os.link)
for name in ('工作台.html','启动声屿.exe'):shutil.copyfile(root/name,dest/name)
for name in ('core','ui'):shutil.copytree(root/name,dest/name,dirs_exist_ok=True)
samples=dest/'作品';samples.mkdir(exist_ok=True)
legacy=root.parent/'声屿开发/测试成品/20261216-183142-37bc9086'
if not (samples/legacy.name).exists():shutil.copytree(legacy,samples/legacy.name)
for folder in ('任务','声线','分析'):shutil.copytree(base/folder,dest/'本机数据'/folder,dirs_exist_ok=True)
for f in (base/'导出').iterdir():
 if not (samples/f.name).exists():shutil.copytree(f,samples/f.name)
print('installed')
