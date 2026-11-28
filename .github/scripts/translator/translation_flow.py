#!/usr/bin/env python3
"""
翻译流程模块 - 包含主函数和翻译流程控制逻辑
"""

import os
import sys
import shutil
from typing import Dict, List, Optional, Tuple
from pathlib import Path

from .config import get_all_target_languages, BATCH_SIZE, MAX_CONTEXT, MIN_KEYS_FOR_CONTEXT, ASSETS_DIR, TRANSLATE_DIR
from .logging import log_progress, log_section, log_section_end, ProgressTracker, flush_logs
from .translator import DeepSeekTranslator
from .git_changes import get_git_changes
from .file_ops import (
    get_namespace_list,
    load_authoritative_translations,
    load_namespace_translations_from_translate,
    save_namespace_translations,
    delete_namespace_translations,
    get_merged_reference_translations,
    get_translation_source,
    get_untranslated_source,
    get_context_for_keys,
)
from .config import KeyChange, FileChanges, ChangeType


def check_missing_translation_files() -> List[Tuple[str, str]]:
    """检查缺失的翻译文件

    只报告该语言仍有待翻译键的缺失文件：若某语言的全部键都由 assets 权威定义，
    则它本就不需要 translate 文件。

    Returns:
        List[Tuple[str, str]]: 缺失文件的 (namespace, lang_code) 列表
    """
    missing_files = []

    # 获取所有命名空间
    namespaces = get_namespace_list()

    for namespace in namespaces:
        # 检查是否存在任何语言文件
        namespace_lang_dir = Path(ASSETS_DIR) / namespace / "lang"
        if not namespace_lang_dir.exists():
            continue

        # 检查是否有任何语言文件存在
        has_lang_files = any(f.suffix == '.json' for f in namespace_lang_dir.glob('*.json'))
        if not has_lang_files:
            continue

        source_dict = get_merged_reference_translations(namespace)
        if not source_dict:
            continue

        # 检查每种目标语言的翻译文件
        for lang_code, _ in get_all_target_languages().items():
            translate_file = Path(TRANSLATE_DIR) / namespace / "lang" / f"{lang_code}.json"
            if translate_file.exists():
                continue
            if not get_translation_source(namespace, lang_code, source_dict):
                continue  # 该语言的键全部由 assets 权威定义
            missing_files.append((namespace, lang_code))

    if missing_files:
        log_progress(f"发现 {len(missing_files)} 个缺失的翻译文件")
        for namespace, lang_code in missing_files[:5]:  # 只显示前5个
            log_progress(f"  缺失: {namespace}/{lang_code}.json")
        if len(missing_files) > 5:
            log_progress(f"  ... 还有 {len(missing_files) - 5} 个文件")

    return missing_files


def create_virtual_changes_for_missing_files(missing_files: List[Tuple[str, str]]) -> List[FileChanges]:
    """为缺失的翻译文件创建虚拟变更

    Args:
        missing_files: 缺失文件的 (namespace, lang_code) 列表

    Returns:
        List[FileChanges]: 虚拟变更列表
    """
    # 按命名空间分组
    namespace_groups = {}
    for namespace, lang_code in missing_files:
        if namespace not in namespace_groups:
            namespace_groups[namespace] = []
        namespace_groups[namespace].append(lang_code)

    virtual_changes = []

    for namespace, lang_codes in namespace_groups.items():
        # 使用合并后的参考翻译以获取所有键
        source_dict = get_merged_reference_translations(namespace)
        if not source_dict:
            continue

        # 为每个缺失的语言文件创建补全任务
        for lang_code in lang_codes:
            pending = get_translation_source(namespace, lang_code, source_dict)
            if not pending:
                continue
            keys = [KeyChange(key=key, operation=ChangeType.ADDED.value) for key in pending]
            virtual_changes.append(FileChanges(namespace=namespace, lang_code=lang_code, keys=keys))
            log_progress(f"为命名空间 {namespace} -> {lang_code} 创建缺失文件补全任务：{len(keys)} 个键")

    return virtual_changes


def create_virtual_changes_for_missing_keys() -> List[FileChanges]:
    """为已有翻译文件中的缺失键创建虚拟变更，只扫描缺失键，忽略输出目录的修改"""
    virtual_changes: List[FileChanges] = []

    # 遍历所有命名空间
    for namespace in get_namespace_list():
        # 使用合并后的参考翻译获取完整键集合
        source_dict = get_merged_reference_translations(namespace)
        if not source_dict:
            continue

        # 遍历所有目标语言
        for lang_code, _ in get_all_target_languages().items():
            translate_file = Path(TRANSLATE_DIR) / namespace / "lang" / f"{lang_code}.json"
            if not translate_file.exists():
                # 文件缺失的场景由 create_virtual_changes_for_missing_files 处理
                continue

            missing_keys = list(get_untranslated_source(namespace, lang_code, source_dict))
            if not missing_keys:
                continue

            keys = [KeyChange(key=key, operation=ChangeType.ADDED.value) for key in missing_keys]
            virtual_changes.append(FileChanges(namespace=namespace, lang_code=lang_code, keys=keys))
            log_progress(f"为命名空间 {namespace} -> {lang_code} 创建缺失键补全任务：{len(keys)} 个键")

    return virtual_changes


def perform_cleanup_extra_keys():
    """清理 translate 中不应存在的键，并保存更新

    两类键会被移除：
    - 源中已不存在的键（多余键）
    - 该语言已由 assets 提供权威译文的键（构建时覆盖 translate，机器译文无意义）

    某语言的机器译文被清空时直接删除该文件；translate 中存在文件即表示有机器译文。
    """
    log_progress("开始清理多余的键值对...")
    cleaned_count = 0
    total_keys_removed = 0
    deleted_files = 0

    # 获取所有命名空间
    all_namespaces = get_namespace_list()
    log_progress(f"处理的命名空间: {', '.join(all_namespaces)}")

    for namespace in all_namespaces:
        # 获取源字典（参考翻译）
        source_dict = get_merged_reference_translations(namespace)
        if not source_dict:
            log_progress(f"⚠️ 命名空间 {namespace} 没有源字典", "warning")
            continue

        log_progress(f"命名空间 {namespace} 源字典包含 {len(source_dict)} 个键")

        # 获取所有目标语言
        for lang_code, lang_name in get_all_target_languages().items():
            # 加载现有翻译（仅检查 translate 目录；assets 在构建时合并，不参与完整性检查）
            existing_translations = load_namespace_translations_from_translate(namespace, lang_code)
            if not existing_translations:
                # 该语言的键全部由 assets 权威定义时本就没有 translate 文件，不算异常
                if get_translation_source(namespace, lang_code, source_dict):
                    log_progress(f"⚠️ 未在 translate 目录找到翻译文件: {namespace} -> {lang_code}", "warning")
                continue

            log_progress(f"检查 {namespace} -> {lang_code}: 包含 {len(existing_translations)} 个键")

            # 多余的键：源中不存在，或该语言已有 assets 权威译文
            source_keys = set(source_dict)
            authoritative_keys = set(load_authoritative_translations(namespace, lang_code))
            keys_to_remove = [key for key in existing_translations if key not in source_keys or key in authoritative_keys]

            if not keys_to_remove:
                log_progress(f"✓ {namespace} -> {lang_code}: 没有多余键", "info")
                continue

            log_progress(f"发现 {len(keys_to_remove)} 个多余键: {', '.join(keys_to_remove[:5])}{' 等' if len(keys_to_remove) > 5 else ''}")

            for key in keys_to_remove:
                del existing_translations[key]

            try:
                if existing_translations:
                    saved = save_namespace_translations(namespace, lang_code, existing_translations)
                else:
                    saved = delete_namespace_translations(namespace, lang_code)
                    if saved:
                        deleted_files += 1
                        log_progress(f"✓ 删除 {namespace} -> {lang_code}: 该语言已无机器译文", "info")
                if saved:
                    cleaned_count += 1
                    total_keys_removed += len(keys_to_remove)
                    if existing_translations:
                        log_progress(f"✓ 清理 {namespace} -> {lang_code}: 移除了 {len(keys_to_remove)} 个多余键", "info")
                else:
                    log_progress(f"✗ 清理失败: {namespace} -> {lang_code}", "error")
            except Exception as e:
                log_progress(f"✗ 清理时发生错误: {namespace} -> {lang_code}, 错误: {str(e)}", "error")

    # 清理 translate/ 下不在 assets/ 中的未知命名空间目录
    if os.path.isdir(TRANSLATE_DIR):
        for entry in os.listdir(TRANSLATE_DIR):
            entry_path = os.path.join(TRANSLATE_DIR, entry)
            if os.path.isdir(entry_path) and entry not in all_namespaces:
                shutil.rmtree(entry_path)
                log_progress(f"✓ 删除了未知命名空间目录: {entry_path}")

    log_progress(f"清理完成，共清理了 {cleaned_count} 个文件（删除 {deleted_files} 个），移除了 {total_keys_removed} 个多余键")


def continue_full_translation(translator, progress_tracker, namespaces):
    """继续执行全量翻译的剩余逻辑 - 全并发版本"""
    log_progress("开始准备所有翻译请求...")

    # 第一阶段：收集所有需要翻译的内容
    all_translation_tasks = []
    force_translate = os.getenv('FORCE_TRANSLATE', '0') == '1'

    for namespace in namespaces:
        # 使用合并后的参考翻译
        source_dict = get_merged_reference_translations(namespace)
        if not source_dict:
            log_progress(f"跳过命名空间 {namespace}：无法加载合并参考翻译", "warning")
            continue

        log_progress(f"✓ 命名空间 {namespace}：{len(source_dict)} 个键值对")

        for lang_code, lang_name in get_all_target_languages().items():
            # 权威键由 assets 提供，永不进入翻译；增量模式再排除 translate 中已有的译文
            if force_translate:
                keys_to_translate = get_translation_source(namespace, lang_code, source_dict)
            else:
                keys_to_translate = get_untranslated_source(namespace, lang_code, source_dict)

            if not keys_to_translate:
                continue

            # 加载已有翻译（仅从translate目录）
            existing_translate = load_namespace_translations_from_translate(namespace, lang_code)

            all_translation_tasks.append({
                'namespace': namespace,
                'lang_code': lang_code,
                'lang_name': lang_name,
                'texts': keys_to_translate,
                'existing_translations': existing_translate
            })

    if not all_translation_tasks:
        log_progress("所有内容已翻译完成")
        return

    log_progress(f"✓ 准备完成：{len(all_translation_tasks)} 个翻译任务")

    # 第二阶段：准备所有翻译请求
    log_progress("准备翻译请求...")
    all_requests = []

    for task in all_translation_tasks:
        prepared_texts = translator.prepare_texts_for_translation(task['texts'])
        target_languages = [(task['lang_code'], task['lang_name'])]

        # 创建翻译请求
        requests = translator.prepare_translation_requests(prepared_texts, target_languages, batch_size=BATCH_SIZE, namespace=task['namespace'])

        # 为每个请求添加任务信息
        for request in requests:
            request.namespace = task['namespace']
            request.existing_translations = task['existing_translations']
            all_requests.append(request)

    log_progress(f"✓ 生成了 {len(all_requests)} 个翻译请求")

    # 第三阶段：一次性并发执行所有请求
    log_progress("开始全并发翻译...")
    results_by_namespace_and_language = translator.execute_requests_concurrently(all_requests)

    # 第四阶段：保存翻译结果
    log_progress("保存翻译结果...")
    saved_count = 0

    for task in all_translation_tasks:
        namespace = task['namespace']
        lang_code = task['lang_code']
        existing_translations = task['existing_translations']

        # 获取该任务的翻译结果
        if (namespace in results_by_namespace_and_language and
            lang_code in results_by_namespace_and_language[namespace]):
            translated_results = results_by_namespace_and_language[namespace][lang_code]

            # 计算真正的新翻译数量
            if force_translate:
                # 强制翻译模式：所有翻译结果都是新的（覆盖现有翻译）
                final_translations = translated_results
                new_translations_count = len(translated_results)
            else:
                # 增量翻译模式：translated_results中的所有键都是新的
                # （因为keys_to_translate已经过滤掉了existing_translations中存在的键）
                new_translations_count = len(translated_results)
                final_translations = existing_translations.copy()
                final_translations.update(translated_results)

            # 保存翻译结果
            if save_namespace_translations(namespace, lang_code, final_translations):
                saved_count += 1
                log_progress(f"✓ {namespace} -> {lang_code}: {new_translations_count} 个新翻译")
            else:
                log_progress(f"✗ 保存失败: {namespace} -> {lang_code}", "error")
        else:
            log_progress(f"✗ 未找到翻译结果: {namespace} -> {lang_code}", "warning")

    log_progress(f"🎉 全并发翻译完成！成功保存 {saved_count}/{len(all_translation_tasks)} 个翻译文件")

    # 翻译完成后统一执行清理
    perform_cleanup_extra_keys()
    flush_logs()


def run_full_translation(translator):
    """运行全量翻译（原有逻辑）"""
    # 获取所有命名空间
    log_progress("扫描命名空间...")
    namespaces = get_namespace_list()
    if not namespaces:
        log_progress("错误：未找到任何命名空间", "error")
        sys.exit(1)

    log_progress(f"✓ 找到 {len(namespaces)} 个命名空间: {', '.join(namespaces)}")
    # 计算需要翻译的语言数
    target_lang_count = len(get_all_target_languages())
    log_progress(f"✓ 目标语言: {target_lang_count} 种")

    # 创建进度跟踪器
    progress_tracker = ProgressTracker(target_lang_count, len(namespaces))

    log_section_end()

    # 调用原有的翻译逻辑
    continue_full_translation(translator, progress_tracker, namespaces)


def run_smart_translation(translator):
    """运行智能差异翻译（一次性并发；基于Git差异收集键名）"""
    # 使用 Git 收集每个源目录语言文件的键级差异，随后在合并源文本上处理
    file_changes = get_git_changes()

    # 检查输出文件缺失情况
    missing_translations = check_missing_translation_files()

    if missing_translations:
        virtual_changes = create_virtual_changes_for_missing_files(missing_translations)
        file_changes.extend(virtual_changes)
        log_progress(f"为 {len(missing_translations)} 个缺失文件创建补全翻译任务")

    # 已有翻译文件的缺失键补全任务
    missing_key_changes = create_virtual_changes_for_missing_keys()
    if missing_key_changes:
        file_changes.extend(missing_key_changes)
        log_progress(f"为已有翻译文件创建缺失键补全任务：{len(missing_key_changes)} 个变更")

    if not file_changes:
        log_progress("未检测到差异或缺失，跳过翻译")
        perform_cleanup_extra_keys()
        return

    log_progress(f"检测到 {len(file_changes)} 个变更任务")

    # 注意：删除键在后续清理过程中处理，这里忽略删除键

    # 同一 (namespace, lang) 可能同时来自 Git 差异与缺失键扫描，先按语言聚合去重
    # 值: 键 -> 重命名来源键（None 表示需要正常翻译）
    pending: Dict[Tuple[str, str], Dict[str, Optional[str]]] = {}
    source_cache: Dict[str, Dict[str, str]] = {}

    for changes in file_changes:
        # 使用合并后的参考翻译
        if changes.namespace not in source_cache:
            source_cache[changes.namespace] = get_merged_reference_translations(changes.namespace) or {}
        source_dict = source_cache[changes.namespace]
        if not source_dict:
            log_progress(f"无法加载命名空间 {changes.namespace} 的合并参考翻译", "error")
            continue

        if not changes.keys:
            continue

        # 键 -> 重命名来源键；None 表示需要正常翻译
        target_keys: Dict[str, Optional[str]] = {kc.key: kc.renamed_from for kc in changes.keys}

        # 目标语言列表：默认所有语言；虚拟变更只针对其指定的语言
        target_languages = get_all_target_languages().copy()
        if changes.lang_code:
            if changes.lang_code in target_languages:
                target_languages = {changes.lang_code: target_languages[changes.lang_code]}
            else:
                log_progress(f"  未知的语言代码: {changes.lang_code}，跳过翻译")
                continue

        for lang_code in target_languages:
            bucket = pending.setdefault((changes.namespace, lang_code), {})
            for key, renamed_from in target_keys.items():
                if key not in bucket or renamed_from:
                    bucket[key] = renamed_from

    # 收集所有翻译任务（一次性并发）
    all_translation_tasks = []
    for (namespace, lang_code), target_keys in pending.items():
        lang_name = get_all_target_languages()[lang_code]
        source_dict = source_cache[namespace]

        # 该语言已由 assets 权威定义的键不参与翻译（源变更同样不触发）
        allowed_keys = get_translation_source(namespace, lang_code, source_dict)
        target_keys = {key: renamed_from for key, renamed_from in target_keys.items() if key in allowed_keys}
        if not target_keys:
            continue

        existing_translations = load_namespace_translations_from_translate(namespace, lang_code)

        # 重命名（值未变）：直接把旧键译文复制到新键，避免重复调用 API
        keys_to_translate: List[str] = []
        reused_count = 0
        for key, renamed_from in target_keys.items():
            if renamed_from:
                if key in existing_translations:
                    continue  # 已有译文，无需重新翻译
                if renamed_from in existing_translations:
                    existing_translations[key] = existing_translations[renamed_from]
                    reused_count += 1
                    continue
            keys_to_translate.append(key)

        if not keys_to_translate:
            if reused_count and save_namespace_translations(namespace, lang_code, existing_translations):
                log_progress(f"✓ {namespace} -> {lang_code}: {reused_count} 个重命名键复用旧译文（无需翻译）")
            continue

        # 上下文策略：若少于10条则补齐上下文到10条；否则仅目标键
        if len(keys_to_translate) < MIN_KEYS_FOR_CONTEXT:
            context_dict = get_context_for_keys(source_dict, keys_to_translate, max_context=MAX_CONTEXT, force_context=False)
            log_progress(f"差异翻译上下文补充：{len(keys_to_translate)} 个目标键 + {len(context_dict) - len(keys_to_translate)} 个上下文键 = {len(context_dict)} 个键值对")
        else:
            context_dict = {k: source_dict[k] for k in keys_to_translate if k in source_dict}
            log_progress(f"差异翻译：{len(context_dict)} 个键值对（无需添加上下文）")

        all_translation_tasks.append({
            'namespace': namespace,
            'lang_code': lang_code,
            'lang_name': lang_name,
            'context_dict': context_dict,
            'keys_to_translate': keys_to_translate,
            'existing_translations': existing_translations,
            'reused_count': reused_count
        })

    if not all_translation_tasks:
        log_progress("没有需要执行的翻译任务")
        perform_cleanup_extra_keys()
        return

    log_progress(f"准备 {len(all_translation_tasks)} 个翻译任务（全局并发）")

    # 统一准备与并发请求
    all_requests = []
    for task in all_translation_tasks:
        prepared_context = translator.prepare_texts_for_translation(task['context_dict'])
        target_languages_list = [(task['lang_code'], task['lang_name'])]
        requests = translator.prepare_translation_requests(prepared_context, target_languages_list, batch_size=BATCH_SIZE, silent=True)
        for request in requests:
            request.namespace = task['namespace']
            request.keys_to_translate = task['keys_to_translate']
            request.existing_translations = task['existing_translations']
            all_requests.append(request)

    log_progress(f"开始并发翻译 {len(all_requests)} 个请求...")
    results_by_namespace_and_language = translator.execute_requests_concurrently(all_requests)

    # 保存结果
    saved_count = 0
    for task in all_translation_tasks:
        ns = task['namespace']
        lang = task['lang_code']
        keys = task['keys_to_translate']
        existing = task['existing_translations']
        reused_count = task.get('reused_count', 0)
        translated = results_by_namespace_and_language.get(ns, {}).get(lang, {})
        target_translations = {k: translated[k] for k in keys if k in translated}
        if not target_translations and not reused_count:
            log_progress(f"✗ 未获得翻译结果: {ns} -> {lang}", "warning")
            continue
        final = existing.copy()
        final.update(target_translations)
        if save_namespace_translations(ns, lang, final):
            saved_count += 1
            message = f"✓ {ns} -> {lang}: {len(target_translations)} 个新翻译"
            if reused_count:
                message += f"（另 {reused_count} 个重命名键复用旧译文）"
            log_progress(message)
        else:
            log_progress(f"✗ 保存失败: {ns} -> {lang}", "error")

    log_progress(f"✓ 成功保存 {saved_count}/{len(all_translation_tasks)} 个翻译文件")

    log_section("智能翻译完成")
    log_progress("🎉 所有变更已处理完成！")
    perform_cleanup_extra_keys()
    log_section_end()


def main():
    """主函数"""
    log_section("翻译脚本启动")

    # 检查环境变量
    api_key = os.getenv('DEEPSEEK_API_KEY')
    if not api_key:
        log_progress("错误：未找到DEEPSEEK_API_KEY环境变量", "error")
        sys.exit(1)

    log_progress("✓ API密钥已配置")

    # 模型与思考开关
    model = os.getenv('DEEPSEEK_MODEL', 'deepseek-flash')
    thinking = os.getenv('DEEPSEEK_THINKING', '1') == '1'
    log_progress(f"模型: {model} | 思考: {'开启' if thinking else '关闭'}")

    # 创建翻译器
    translator = DeepSeekTranslator(api_key, model=model, thinking=thinking)
    log_progress("✓ 翻译器初始化完成")

    # 检查翻译模式
    force_translate = os.getenv('FORCE_TRANSLATE', '0') == '1'

    if force_translate:
        log_progress("🔄 强制翻译模式：将重新翻译所有内容（使用合并翻译逻辑）")
        # 使用全量翻译逻辑（已集成合并翻译）
        run_full_translation(translator)
    else:
        log_progress("🔍 智能翻译模式：检测Git变更（使用合并翻译逻辑）")
        # 使用智能差异翻译逻辑（已集成合并翻译）
        run_smart_translation(translator)
