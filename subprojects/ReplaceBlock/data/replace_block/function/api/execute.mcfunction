$data modify storage replace_block:data settings set from storage $(storage) replace_block
# 配置检测成功就透传call_main返回值
    # 生成一个marker作为命令执行者，以便后续读取Pos数据
    # 虽然几乎所有实体都拥有Pos数据，但命令方块作为调用者时没有
execute if function replace_block:api/private/check_config \
    summon marker run return run \
    function replace_block:api/private/call_main with storage replace_block:data settings
# 配置无效，清理并退出
data remove storage replace_block:data temp
data remove storage replace_block:data settings
scoreboard objectives remove rb.tmp.config_check
return fail
