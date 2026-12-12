## 将一个tnt实体还原为tnt方块
# 执行者应为tnt实体，执行位置应为实体位置

# 先destroy原位方块，使其掉落
    # 已经是空气则不执行，避免不必要的方块更新
execute unless block ~ ~ ~ air run setblock ~ ~ ~ air destroy
# 放置tnt方块，strict下不会产生方块更新，所以即使旁边有红石信号也不会再次激活
setblock ~ ~ ~ tnt strict
# 杀掉tnt实体
kill
