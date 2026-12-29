"""Run a checkpointed collection with injected input, output and control ports."""
from ..domain.policy import PART_SIZE
from ..ports import Checkpoint, Control, Export, Notices, ProductSource, Progress


def run(source: ProductSource, store: Checkpoint, export: Export, notice: Notices,
        limiter: Control, live: Progress | None, *, todo: int, rate: float,
        show_sources: bool, directory: str, emit) -> int:
    count = store.saved()
    for part in range(1, count // PART_SIZE + 1):
        if not export.exists(part):
            export.publish(part)

    completed = 0
    failed = 0
    if live:
        live.update(0, todo, count, PART_SIZE)
    notice.send(f"Bắt đầu · {todo:,} ID cần xử lý · đã lưu {count:,} · {rate:g} req/s")
    def summary():
        return (f"Phiên này {completed:,}/{todo:,} ID · lỗi {failed:,} · "
                f"đã lưu tổng cộng {count:,} sản phẩm · {limiter.attempts:,} request")
    try:
        for product_id, payload, error, endpoint in source():
            seq = count + 1 if payload is not None else None
            store.record(product_id, payload, error, seq, endpoint)
            completed += 1
            failed += int(payload is None)
            if seq is not None:
                count = seq
            if live:
                live.update(completed, todo, count, PART_SIZE)
            full = seq is not None and seq % PART_SIZE == 0
            if full or completed % 100 == 0:
                store.commit()
                if full:
                    export.publish(count // PART_SIZE)
                emit(f"{completed}/{todo} processed, {count} products saved", flush=True)
                notice.progress(summary())
                if not export.space_available():
                    limiter.pause("Low disk space")
    except KeyboardInterrupt:
        limiter.pause("Interrupted")
    finally:
        store.commit()
    export.write_errors()
    if show_sources:
        for url, total, valid in store.totals():
            emit(f"{url or 'Legacy'}: {valid}/{total} products in checkpoint")
    if limiter.reason:
        notice.send(f"Tạm dừng · {limiter.reason} · {summary()}")
        emit(f"Paused: {limiter.reason}. Run again to resume.")
        return 2
    if count % PART_SIZE:
        export.publish(count // PART_SIZE + 1)
    emit(f"{count} products in {directory}, {limiter.attempts} requests")
    errors = int(store.has_errors())
    notice.send(("Hoàn tất, xem errors.csv · " if errors else "Hoàn tất · ") + summary())
    return errors
