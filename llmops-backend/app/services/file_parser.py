# 文件解析器，支持 txt/md/pdf/py/json 格式提取纯文本（CPU 密集型 PDF 解析下放工作线程池，不阻塞事件循环）。
import fitz  # PyMuPDF
from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool


def _extract_pdf_bytes(content: bytes) -> str:
    doc = fitz.open(stream=content, filetype="pdf")
    try:
        texts = []
        for page in doc:
            text = page.get_text()
            if text.strip():
                texts.append(text)
        return "\n\n".join(texts)
    finally:
        doc.close()


async def parse_file(file: UploadFile) -> str:
    """根据文件扩展名分发到对应的解析器。"""
    if not file.filename:
        raise ValueError("文件名不能为空")

    ext = file.filename.split(".")[-1].lower()

    match ext:
        case "txt" | "md" | "py" | "json":
            content = await file.read()
            try:
                return content.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise ValueError("文本文件不是 UTF-8 编码，请另存为 UTF-8 后重新上传")
        case "pdf":
            return await parse_pdf(file)
        case _:
            raise ValueError(f"不支持的文件类型: {ext}")


async def parse_pdf(file: UploadFile) -> str:
    """解析 PDF 文件，在工作线程池中提取文本，防止阻塞主事件循环。"""
    content = await file.read()
    return await run_in_threadpool(_extract_pdf_bytes, content)
