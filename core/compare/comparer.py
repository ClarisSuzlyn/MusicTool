from core.utils.logger_config import get_logger
logger = get_logger(__name__)

def compare_songs(list_a: list, list_b: list, mode: str = "name_only"):
    """
    歌单对比核心函数
    """
    logger.info(f"开始歌单对比，模式：{mode}，歌单A：{len(list_a)}，歌单B：{len(list_b)}")
    result = {
        "repeat": [],
        "onlyA": [],
        "onlyB": [],
        "final": [],
        "suspectA": [],
        "suspectB": []
    }

    if mode == "name_only":
        name_set_a = {s["clean_name"] for s in list_a}
        name_set_b = {s["clean_name"] for s in list_b}
        repeat_names = name_set_a & name_set_b
        only_a_names = name_set_a - repeat_names
        only_b_names = name_set_b - repeat_names
        name_map_a = {s["clean_name"]: s for s in list_a}
        name_map_b = {s["clean_name"]: s for s in list_b}
        result["repeat"] = [name_map_a[n] for n in repeat_names]
        result["onlyA"] = [name_map_a[n] for n in only_a_names]
        result["onlyB"] = [name_map_b[n] for n in only_b_names]
        result["final"] = result["onlyA"] + result["onlyB"]
    else:
        set_a = {(s["clean_name"], frozenset(s["clean_singer"])) for s in list_a}
        set_b = {(s["clean_name"], frozenset(s["clean_singer"])) for s in list_b}
        same = set_a & set_b
        only_a = set_a - set_b
        only_b = set_b - set_a
        map_a = {(s["clean_name"], frozenset(s["clean_singer"])): s for s in list_a}
        map_b = {(s["clean_name"], frozenset(s["clean_singer"])): s for s in list_b}
        result["repeat"] = [map_a[s] for s in same]
        result["onlyA"] = [map_a[s] for s in only_a]
        result["onlyB"] = [map_b[s] for s in only_b]
        result["final"] = result["onlyA"] + result["onlyB"]

    # 同名不同歌手
    all_names = {s["clean_name"] for s in list_a + list_b}
    multi_singer_names = []
    for name in all_names:
        all_singers = set()
        for s in list_a + list_b:
            if s["clean_name"] == name:
                all_singers.update(s["clean_singer"])
        if len(all_singers) > 1:
            multi_singer_names.append(name)
    multi_singer_names.sort()

    def extract_ordered_songs(song_list, ordered_names):
        ordered_result = []
        seen_keys = set()
        for name in ordered_names:
            for s in song_list:
                if s["clean_name"] == name:
                    key = (s["clean_name"], frozenset(s["clean_singer"]))
                    if key not in seen_keys:
                        seen_keys.add(key)
                        ordered_result.append(s)
        return ordered_result

    result["suspectA"] = extract_ordered_songs(list_a, multi_singer_names)
    result["suspectB"] = extract_ordered_songs(list_b, multi_singer_names)

    logger.info(f"对比完成：重复 {len(result['repeat'])}，仅A {len(result['onlyA'])}，仅B {len(result['onlyB'])}，同名不同歌手 {len(multi_singer_names)}")
    return result