import time
from enum import Enum
from .name_classifier import classify_audio_by_name, NameClassifyResult
from .audio_classifier import AudioClassifier
from core.utils.logger_config import get_logger
logger = get_logger(__name__)


class ClassifyMode(Enum):
    FAST = "fast"
    STANDARD = "standard"
    STRICT = "strict"
    ENHANCED = "enhanced"


class ClassifyPipeline:
    def __init__(self, mode: ClassifyMode = ClassifyMode.STANDARD, model_name: str = "small", device: str = "auto"):
        self.mode = mode
        self.model_name = model_name
        self.device = device
        self.audio_classifier = None
        self.deps_ok = True
        self.dep_msg = ""
        self.cancel_requested = False
        logger.info(f"初始化，模式：{mode.value}，模型：{model_name}，设备：{device}")
        self._check_audio_deps()
        self.total = 0
        self.audio_checked_count = 0

    def _check_audio_deps(self):
        try:
            enable_transcribe = (self.mode in (ClassifyMode.STRICT, ClassifyMode.ENHANCED))
            self.audio_classifier = AudioClassifier(
                enable_transcribe=enable_transcribe,
                model_name=self.model_name,
                device=self.device
            )
            self.deps_ok, self.dep_msg = self.audio_classifier._check_deps()
        except Exception as e:
            self.deps_ok = False
            self.dep_msg = f"音频识别依赖不可用，标准/严格模式将降级为快速模式。错误：{e}"
        logger.info(f"依赖检查结果：{'可用' if self.deps_ok else '不可用'} - {self.dep_msg}")

    def cancel(self):
        self.cancel_requested = True
        logger.info("收到取消请求")

    def _cleanup_audio_resources(self):
        """释放 audio_classifier 占用的 GPU 内存（完整清理）"""
        try:
            if self.audio_classifier:
                if hasattr(self.audio_classifier, '_whisper_model'):
                    self.audio_classifier._whisper_model = None
                self.audio_classifier = None

            import gc
            gc.collect()

            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except Exception:
            pass

    def classify_files(self, file_list, progress_callback=None) -> dict:
        self.total = len(file_list)
        self.audio_checked_count = 0
        self.cancel_requested = False
        result = {
            "chinese": [], "japanese": [], "korean": [],
            "english": [], "instrumental": [], "other": [], "unknown": []
        }
        if self.total == 0:
            return result

        logger.info(f"开始分类，共 {self.total} 个文件，模式：{self.mode.value}")
        start_all = time.time()

        logger.info("执行文件名粗分类...")
        name_results = []
        for f in file_list:
            res = classify_audio_by_name(f)
            name_results.append((f, res))
        temp_count = {}
        for _, res in name_results:
            temp_count[res.lang] = temp_count.get(res.lang, 0) + 1
        logger.info(f"文件名分类完成，分布：{temp_count}")

        # ---- 快速模式 ----
        if self.mode == ClassifyMode.FAST:
            for f, res in name_results:
                result[res.lang].append(f)
            logger.info("快速模式完成")
            self._cleanup_audio_resources()
            return result

        # ---- 根据模式决定音频校验范围 ----
        if self.mode == ClassifyMode.STANDARD:
            # 标准模式：仅校验低置信度文件（need_audio_check=True）
            for f, res in name_results:
                if not res.need_audio_check:
                    result[res.lang].append(f)
            need_check = [(f, res) for f, res in name_results if res.need_audio_check]
            logger.info(
                f"标准模式：高置信度直接返回 {len(name_results) - len(need_check)} 个，需校验 {len(need_check)} 个")

        else:  # ClassifyMode.STRICT
            # 严格模式：白名单/BGM命中（confidence=100）直接返回，其余全部校验
            for f, res in name_results:
                if res.confidence == 100:
                    result[res.lang].append(f)
            need_check = [(f, res) for f, res in name_results if res.confidence != 100]
            logger.info(f"严格模式：白名单直接返回 {len(name_results) - len(need_check)} 个，需校验 {len(need_check)} 个")

        if not need_check:
            logger.info("无需音频校验，直接返回文件名分类结果")
            self._cleanup_audio_resources()
            return result

        self.audio_checked_count = len(need_check)
        logger.info("开始音频校验...")

        for idx, (f_info, name_res) in enumerate(need_check):
            if self.cancel_requested:
                logger.info(f"用户取消，已处理 {idx}/{len(need_check)} 个文件")
                break

            file_name = f_info['name']
            logger.info(f"处理 ({idx+1}/{len(need_check)})：{file_name}")
            if progress_callback:
                per = int((idx + 1) / len(need_check) * 100)
                progress_callback(per, f"音频校验 ({idx+1}/{len(need_check)})：{file_name}")

            start_time = time.time()

            try:
                audio_res = self.audio_classifier.classify_file(f_info["path"])
                elapsed = time.time() - start_time

                from dataclasses import asdict
                audio_dict = asdict(audio_res)
                f_info_extended = f_info.copy()
                f_info_extended.update(audio_dict)
                f_info_extended["elapsed_time"] = elapsed
                f_info_extended["classify_lang"] = None

                if audio_res.is_instrumental:
                    logger.info(f"  -> 音频判定为纯音乐 (耗时 {elapsed:.2f}s)")
                    f_info_extended["classify_lang"] = "instrumental"
                    result["instrumental"].append(f_info_extended)
                    continue

                if audio_res.language != "unknown" and audio_res.lang_confidence >= 0.3:
                    final_lang = audio_res.language
                    logger.info(f"  -> 音频识别语种：{final_lang} (置信度 {audio_res.lang_confidence:.3f})")
                else:
                    final_lang = "unknown"
                    logger.info("  -> 音频识别语种不可靠，归入 unknown")

                if name_res.lang == "instrumental":
                    if (audio_res.language != "unknown" and
                            audio_res.lang_confidence >= 0.8 and
                            audio_res.high_conf_ratio >= 0.5):
                        final_lang = audio_res.language
                        logger.info(f"  -> 文件名标记纯音乐，但音频识别高置信度，覆盖为 {final_lang}")
                    else:
                        final_lang = "instrumental"
                        logger.info("  -> 文件名标记纯音乐，条件不足，维持纯音乐")
                        f_info_extended["classify_lang"] = "instrumental"
                        result["instrumental"].append(f_info_extended)
                        continue

                f_info_extended["classify_lang"] = final_lang
                result[final_lang].append(f_info_extended)
                logger.info(f"  -> 最终归入：{final_lang} (耗时 {elapsed:.2f}s)")

            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"  -> 音频识别异常，归入 unknown (耗时 {elapsed:.2f}s)，错误：{e}")
                result["unknown"].append(f_info)

        total_time = time.time() - start_all
        result_summary = ', '.join(f"{k}:{len(v)}" for k, v in result.items())
        logger.info(f"分类完成，总耗时 {total_time:.2f} 秒")
        logger.info(f"最终结果分布：{result_summary}")
        self._cleanup_audio_resources()
        return result

    def reclassify_instrumental(self, file_list, progress_callback=None, is_independent=False):
        self.cancel_requested = False
        logger.info(f"开始模式4复核，共 {len(file_list)} 个文件")
        result = {
            "chinese": [], "japanese": [], "korean": [],
            "english": [], "instrumental": [], "other": [], "unknown": []
        }
        if not file_list:
            return result

        # ---- 独立文件夹模式：先执行文件名分类（白名单/BGM过滤） ----
        original_count = len(file_list)
        if is_independent:
            from .name_classifier import classify_audio_by_name
            logger.info("模式4独立文件夹模式：执行文件名分类（白名单/BGM过滤）...")

            remaining_files = []
            for f_info in file_list:
                name_res = classify_audio_by_name(f_info)
                if name_res.confidence == 100:
                    result[name_res.lang].append(f_info)
                    logger.info(f"  文件名强覆盖：{f_info['name']} → {name_res.lang}")
                else:
                    remaining_files.append(f_info)

            file_list = remaining_files
            logger.info(f"  白名单/BGM直接返回 {original_count - len(file_list)} 个，需校验 {len(file_list)} 个")

            if not file_list:
                logger.info("  所有文件已通过白名单/BGM直接返回，无需音频校验")
                return result

        # ---- 保存并设置模式4参数 ----
        orig_max_windows = self.audio_classifier.max_windows
        orig_instrumental_threshold = self.audio_classifier.instrumental_threshold
        orig_enable_transcribe = self.audio_classifier.enable_transcribe

        from core.utils.config_loader import get_config
        cfg = get_config()
        w = cfg.get("window", {})

        try:
            self.audio_classifier.max_windows = w.get("enhanced_max_windows", 8)
            self.audio_classifier.instrumental_threshold = w.get("enhanced_instrumental_threshold", 0.55)
            self.audio_classifier.enable_transcribe = False

            total = len(file_list)
            for idx, f_info in enumerate(file_list):
                if self.cancel_requested:
                    logger.info(f"用户取消复核，已处理 {idx}/{total}")
                    break
                file_name = f_info['name']
                logger.info(f"复核 ({idx + 1}/{total})：{file_name}")
                if progress_callback:
                    per = int((idx + 1) / total * 100)
                    progress_callback(per, f"模式4复核 ({idx + 1}/{total})：{file_name}")

                try:
                    audio_res = self.audio_classifier.classify_file(f_info["path"])
                    from dataclasses import asdict
                    audio_dict = asdict(audio_res)
                    f_info_extended = f_info.copy()
                    f_info_extended.update(audio_dict)
                    f_info_extended["elapsed_time"] = 0.0

                    if audio_res.is_instrumental:
                        f_info_extended["classify_lang"] = "instrumental"
                        result["instrumental"].append(f_info_extended)
                    else:
                        lang = audio_res.language if audio_res.language in result else "unknown"
                        f_info_extended["classify_lang"] = lang
                        result[lang].append(f_info_extended)
                except Exception as e:
                    logger.error(f"复核异常：{file_name}，{e}")
                    result["unknown"].append(f_info)

        finally:
            # ---- 恢复参数 ----
            self.audio_classifier.max_windows = orig_max_windows
            self.audio_classifier.instrumental_threshold = orig_instrumental_threshold
            self.audio_classifier.enable_transcribe = orig_enable_transcribe
            # ---- 彻底清理 GPU 资源 ----
            try:
                if self.audio_classifier:
                    # 1. 释放模型
                    if hasattr(self.audio_classifier, '_whisper_model'):
                        model = self.audio_classifier._whisper_model
                        self.audio_classifier._whisper_model = None
                        # 显式删除模型引用
                        del model
                    # 2. 调用 audio_classifier 自己的 cleanup
                    if hasattr(self.audio_classifier, 'cleanup'):
                        self.audio_classifier.cleanup()
                    # 3. 删除 audio_classifier
                    self.audio_classifier = None
                # 4. 强制垃圾回收
                import gc
                gc.collect()
                gc.collect()  # 两次确保
                # 5. 清理 CUDA 缓存
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.synchronize()
                    torch.cuda.ipc_collect()  # 收集跨进程内存
            except Exception as e:
                logger.debug(f"清理 GPU 资源时出现异常（可忽略）: {e}")
            # ------------------------------------------------
        summary = ', '.join(f"{k}:{len(v)}" for k, v in result.items())
        logger.info(f"模式4复核完成，分布：{summary}")
        return result

    @staticmethod
    def merge_results(mode3_result, mode4_result):
        """合并模式3和模式4的结果（模式4覆盖纯音乐部分），标记来源"""
        merged = {k: [] for k in mode3_result.keys()}

        for lang in ['chinese', 'japanese', 'korean', 'english', 'other', 'unknown']:
            for f in mode3_result.get(lang, []):
                f_copy = f.copy()
                f_copy['source'] = 'mode3'
                merged[lang].append(f_copy)

        for lang in ['chinese', 'japanese', 'korean', 'english', 'other', 'unknown']:
            for f in mode4_result.get(lang, []):
                merged['instrumental'] = [x for x in merged['instrumental'] if x['path'] != f['path']]
                f_copy = f.copy()
                f_copy['source'] = 'mode4'
                merged[lang].append(f_copy)

        for f in mode4_result.get('instrumental', []):
            f_copy = f.copy()
            f_copy['source'] = 'mode4'
            merged['instrumental'].append(f_copy)

        for k in merged:
            seen = set()
            merged[k] = [x for x in merged[k] if x['path'] not in seen and not seen.add(x['path'])]

        return merged