// Measure the native columns before reflowing rows. A tablet in split screen
// can have much less room than its viewport width suggests.
export function needsRecordCards(table, container, keyCells) {
    if (window.matchMedia("(max-width: 767px)").matches) {
        return true;
    }
    if (!window.matchMedia("(max-width: 1199px), (pointer: coarse)").matches) {
        return false;
    }
    const bounds = container.getBoundingClientRect();
    const pinned = table.tHead?.querySelector(".o_list_actions_header.position-sticky");
    const availableEnd = bounds.left + container.clientLeft + container.clientWidth - (pinned?.offsetWidth || 0);
    const cells = keyCells.filter(cell => cell.getClientRects().length);
    if (!cells.length) {
        return table.offsetWidth > container.clientWidth + 1;
    }
    return cells.some(cell =>
        cell.getBoundingClientRect().right + container.scrollLeft > availableEnd + 1 ||
        columnClipped(table, cell.cellIndex)
    );
}

// Whether a record's value in the column is cut by its width, as an ellipsis does.
function columnClipped(table, index) {
    return Array.from(table.querySelectorAll(":scope > tbody > tr.o_data_row")).some(row => {
        const cell = row.cells[index];
        return cell && [cell, ...cell.querySelectorAll("*")].some(element =>
            element.scrollWidth > element.clientWidth && getComputedStyle(element).overflowX !== "visible"
        );
    });
}

export function observeTableWidth(container, update) {
    let width;
    const observer = new ResizeObserver(() => {
        if (container.clientWidth !== width) {
            width = container.clientWidth;
            update();
        }
    });
    observer.observe(container);
    window.addEventListener("resize", update);
    return () => {
        observer.disconnect();
        window.removeEventListener("resize", update);
    };
}
