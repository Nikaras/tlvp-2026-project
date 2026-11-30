"""Δέντρο κατηγοριών: Composite. Λειτουργίες πάνω στο δέντρο: Visitor."""
from __future__ import annotations
from typing import Any

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping


class CategoryVisitor(ABC):
    """Μία μέθοδος visit ανά συγκεκριμένη κλάση του δέντρου."""

    @abstractmethod
    def visit_category(self, category: Category) -> None: ...

    @abstractmethod
    def visit_group(self, group: CategoryGroup) -> None: ...


class CategoryComponent(ABC):
    """Component: ό,τι ισχύει και για φύλλο και για ομάδα."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.parent: CategoryGroup | None = None

    @property
    def path(self) -> str:
        if self.parent is None or not self.parent.path:
            return self.name
        return f"{self.parent.path}/{self.name}"

    @abstractmethod
    def leaves(self) -> Iterator[Category]: ...

    @abstractmethod
    def find(self, path: str) -> CategoryComponent | None: ...

    @abstractmethod
    def accept(self, visitor: CategoryVisitor) -> None: ...


class Category(CategoryComponent):
    """Leaf: κατηγορία στην οποία μπαίνουν posts."""

    def leaves(self) -> Iterator[Category]:
        yield self

    def find(self, path: str) -> CategoryComponent | None:
        return self if path == self.path else None

    def accept(self, visitor: CategoryVisitor) -> None:
        visitor.visit_category(self)          # διπλή αποστολή (double dispatch)


class CategoryGroup(CategoryComponent):
    """Composite: ενότητα (hobby, study, team) ή ομάδα υποκατηγοριών."""

    def __init__(self, name: str, children: Iterable[CategoryComponent] = ()) -> None:
        super().__init__(name)
        self.children: list[CategoryComponent] = []
        for child in children:
            self.add(child)

    def add(self, child: CategoryComponent) -> None:
        child.parent = self
        self.children.append(child)

    def leaves(self) -> Iterator[Category]:
        for child in self.children:
            yield from child.leaves()

    def find(self, path: str) -> CategoryComponent | None:
        if path == self.path:
            return self
        for child in self.children:
            if found := child.find(path):
                return found
        return None

    def accept(self, visitor: CategoryVisitor) -> None:
        visitor.visit_group(self)


class PostCountVisitor(CategoryVisitor):
    """Πλήθος posts ανά κόμβο· η ομάδα αθροίζει τα παιδιά της."""

    def __init__(self, per_leaf: Mapping[str, int]) -> None:
        self._per_leaf = per_leaf
        self.totals: dict[str, int] = {}

    def visit_category(self, category: Category) -> None:
        self.totals[category.path] = self._per_leaf.get(category.path, 0)

    def visit_group(self, group: CategoryGroup) -> None:
        for child in group.children:
            child.accept(self)
        self.totals[group.path or "all"] = sum(self.totals[c.path] for c in group.children)


class OutlineVisitor(CategoryVisitor):
    """Το δέντρο ως κείμενο με εσοχές. Νέα λειτουργία χωρίς αλλαγή στις κλάσεις του."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self._depth = 0

    def visit_category(self, category: Category) -> None:
        self.lines.append("  " * self._depth + category.name)

    def visit_group(self, group: CategoryGroup) -> None:
        self.lines.append("  " * self._depth + group.name + "/")
        self._depth += 1
        for child in group.children:
            child.accept(self)
        self._depth -= 1

class TreeJsonVisitor(CategoryVisitor):
    """Εξάγει το δέντρο κατηγοριών σε δομή JSON για το UI (ενότητες, ομάδες, φύλλα)."""

    def __init__(self) -> None:
        self._stack: list[list[dict[str, Any]]] = [[]]

    @property
    def nodes(self) -> list[dict[str, Any]]:
        return self._stack[0]

    def visit_category(self, category: Category) -> None:
        self._stack[-1].append({"name": category.name, "path": category.path, "is_leaf": True})

    def visit_group(self, group: CategoryGroup) -> None:
        children_list: list[dict[str, Any]] = []
        self._stack.append(children_list)
        for child in group.children:
            child.accept(self)
        self._stack.pop()
        if not group.name:
            self._stack[-1].extend(children_list)
        else:
            self._stack[-1].append({
                "name": group.name,
                "path": group.path,
                "is_leaf": False,
                "leaves": [{"name": leaf.name, "path": leaf.path} for leaf in group.leaves()],
                "children": children_list,
            })

def default_tree() -> CategoryGroup:
    """Οι τρεις ενότητες της εφαρμογής. Η ρίζα έχει κενό όνομα και δεν φαίνεται στα paths."""
    branches: dict[str, list[CategoryComponent]] = {
        "hobby": [Category("arts"), Category("sports"), Category("reading")],
        "study": [Category("mathematics"),
                  CategoryGroup("computing", [Category("programming"), Category("databases")])],
        "team": [Category("startup"), Category("study-group"), Category("open-source")],
    }
    return CategoryGroup("", [CategoryGroup(name, kids) for name, kids in branches.items()])
