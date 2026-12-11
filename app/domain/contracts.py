PROFILE = {"title": "瓴墨版社·署名版画溯源核查", "summary": "瓴墨版社的三位编目员需要回答买家中英日查询中的版号和作者署名。底本、翻刻和学生临摹会使用同名系列；多份记录还可能引用同一原始库存证据。",
           "direction": "跨语言版号检索和独立证据署名置信", "object": "历史版画印次、版面署名及可回查的独立来源记录",
           "outcome": "给买家附馆册引文和署名风险等级的印次归属核查卡",
           "workflow": ["08:40 对照日文版单载入印次 PN-22。", "08:55 用 moon bridge 按编号及名称查询。",
                        "09:05 查看供应商录入的多条记录引用的是否为同一底册。", "09:20 区分作者、作坊与后来题签。",
                        "09:35 撤回归属于后来翻刻的库册引证。", "09:40 重新按可信档位查印次。"]}
EDITION = {"kind": "edition", "revision": 1, "series": "moon-bridge", "claimed_artist": "kano-yori", "state": "cataloged"}
EVIDENCE = {"kind": "evidence", "active": True, "edition_rev": 1, "revision": 1, "edition": "PN-22", "supports": True}
RECORDS = [
    {**EDITION, "id": "PN-22", "serial": "MB-022", "title": "Moon bridge before spring", "edition_no": 22},
    {**EDITION, "id": "PN-23", "serial": "MB-023", "title": "Moon bridge west plate", "edition_no": 23},
    {**EDITION, "id": "PN-44", "serial": "GT-044", "title": "Garden threshold", "edition_no": 44, "series": "garden-gate"},
    {**EVIDENCE, "id": "EV-001", "origin": "museum-ledger-9", "type": "plate_register", "locator": "M9-12"},
    {**EVIDENCE, "id": "EV-002", "origin": "dealer-ledger-4", "type": "edition_voucher", "locator": "D4-8"},
    {**EVIDENCE, "id": "EV-003", "origin": "museum-ledger-9", "type": "catalog_copy", "locator": "K8-7"},
    {**EVIDENCE, "id": "EV-011", "edition": "PN-23", "origin": "museum-ledger-7", "type": "plate_register", "locator": "M7-4"},
    {**EVIDENCE, "id": "EV-012", "edition": "PN-23", "origin": "later-mark", "type": "catalog_copy", "locator": "K7-1", "supports": False},
]
MAIN = {"text": "月橋", "lang": "ja", "confidence": "supported"}
DEMOS = [(MAIN, "PN-22"), ({"text": "ｍｂ－０２３", "lang": "ja"}, "PN-23"),
         ({"text": "庭门", "lang": "zh"}, "PN-44"), ({"text": "sky road", "lang": "en"}, None)]
POLICY = {"terms": {"moon-bridge": ["moon bridge", "月橋", "月桥", "つきばし"], "garden-gate": ["garden threshold", "庭門", "庭门"]},
          "points": {"plate_register": 5, "edition_voucher": 4, "catalog_copy": 2}, "approval_min": 8,
          "rank_floor": 3, "languages": ["en", "ja", "zh"],
          # One photograph per ledger volume.  Shoot the page whose evidence is
          # unique to that page: a recognisable original seal outranks a
          # complete inscription because no other page can supply it.
          "shoot_priority": ["seal", "inscription"]}
OTHER_POLICY = {**POLICY, "approval_min": 9}
COMMANDS = {"dispute_provenance": "核对当前版次后撤回误归属的来源凭证。",
            "add_provenance_evidence": "按馆藏引证和证据母来源录入支持或反证。",
            "refile_page": "馆册重裱后只改该册登记的原页记录并重定约拍页码。"}
# Desk wording for the same page-change slip; all names run the same operation.
PAGE_CHANGE_COMMANDS = ("refile_page", "change_page", "move_page", "remount_volume",
                        "update_shoot_page", "page_change", "relocate_page", "更页")
PUBLISHER_COMMANDS = set(COMMANDS) | set(PAGE_CHANGE_COMMANDS)
