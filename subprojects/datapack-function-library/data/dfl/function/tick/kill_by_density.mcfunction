## 实体密度过大时清除实体

# 先获取实体密度
function dfl:lib/get_entity_density
# 检查实体密度分数并清除高密度区域实体
$execute as @e at @s \
    if score @s dfl_density matches $(num).. \
    as @e[distance=..10,type=!player,tag=!need] \
    unless entity @s[type=minecraft:villager] \
    run kill @s
# TODO
