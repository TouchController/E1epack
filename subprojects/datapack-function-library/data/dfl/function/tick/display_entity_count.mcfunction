## 在动作栏显示实时实体数量

# 先获取实体数量
function dfl:lib/get_entity_count

title @a actionbar [\
  {\
    "translate": "tick.show.entity.dfl.entity.num",\
    "fallback": "实体数量：%s",\
    "color": "yellow",\
    "with": [\
      {\
        "score": {\
          "name": "entity",\
          "objective": "dfl_scoreboard"\
        },\
        "color": "red"\
      }\
    ]\
  }\
]
