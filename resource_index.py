"""将只读分块索引编译成分段查找代码，避免在手表堆上常驻整张字典。"""


def lookup(name, entries, *, vector=False):
    ordered = sorted(entries)
    if len(dict(ordered))!=len(ordered):
        raise ValueError('分块索引冲突')
    args = 'key, vector' if vector else 'key'

    def emit(rows, indent):
        if len(rows)<=4:
            return ''.join(f'{indent}if (key=={key}) {{ return {value}; }}\n' for key,value in rows)+indent+'return null;\n'
        mid = len(rows)//2
        pivot = rows[mid][0]
        return (f'{indent}if (key<{pivot}) {{\n'+emit(rows[:mid],indent+' ')+
                indent+'} else {\n'+emit(rows[mid:],indent+' ')+indent+'}\n')

    # 限制单个函数大小，避免大型地图的代码集中在一个函数中。
    parts = []
    calls = []
    for i in range(0,len(ordered),48):
        group = ordered[i:i+48]
        func = f'{name}Part{i}'
        parts.append(f' function {func}({args}) {{\n'+emit(group,'  ')+' }\n')
        calls.append(f'  if (key<={group[-1][0]}) {{ return {func}({args}); }}\n')
    return f' function {name}({args}) {{\n'+''.join(calls)+'  return null;\n }\n'+''.join(parts)
