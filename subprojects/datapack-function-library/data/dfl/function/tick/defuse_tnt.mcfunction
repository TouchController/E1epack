## 让tnt无法被激活
# 同时停止播放tnt激活音效

# 选中所有tnt实体，串行将它们还原成方块
    # 如果并行（如多行execute），多个tnt在同一位置时会同时destroy，再同时strict，最终只留下一个方块而没有掉落物
execute as @e[type=tnt] at @s run function dfl:tick/private/restore_tnt_block
# 停止播放音效
stopsound @a block minecraft:entity.tnt.primed
