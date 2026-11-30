from collab.categories import (Category, CategoryGroup, CategoryVisitor, OutlineVisitor,
                               PostCountVisitor, default_tree)


def test_composite_paths_and_leaves() -> None:
    tree = default_tree()
    assert [b.name for b in tree.children] == ["hobby", "study", "team"]
    study = tree.find("study")
    assert study is not None
    assert [leaf.path for leaf in study.leaves()] == [
        "study/mathematics", "study/computing/programming", "study/computing/databases"]
    leaf = tree.find("hobby/arts")                 # ίδια διεπαφή για φύλλο και ομάδα
    assert leaf is not None and [c.path for c in leaf.leaves()] == ["hobby/arts"]
    assert tree.find("hobby/unknown") is None
    assert len(list(tree.leaves())) == 9


def test_visitor_counts_posts_per_subtree() -> None:
    visitor = PostCountVisitor({"study/computing/programming": 2, "study/mathematics": 1,
                                "hobby/arts": 4})
    default_tree().accept(visitor)
    assert visitor.totals["study/computing"] == 2
    assert visitor.totals["study"] == 3
    assert visitor.totals["hobby"] == 4 and visitor.totals["team"] == 0
    assert visitor.totals["all"] == 7


def test_visitor_outline() -> None:
    visitor = OutlineVisitor()
    CategoryGroup("study", [Category("maths"), CategoryGroup("cs", [Category("db")])]).accept(visitor)
    assert visitor.lines == ["study/", "  maths", "  cs/", "    db"]


def test_new_operation_without_touching_the_tree_classes() -> None:
    class DepthVisitor(CategoryVisitor):           # ορίζεται εδώ, όχι στο categories.py
        def __init__(self) -> None:
            self.depth = self.deepest = 0

        def visit_category(self, category: Category) -> None:
            self.deepest = max(self.deepest, self.depth)

        def visit_group(self, group: CategoryGroup) -> None:
            self.depth += 1
            for child in group.children:
                child.accept(self)
            self.depth -= 1

    visitor = DepthVisitor()
    default_tree().accept(visitor)
    assert visitor.deepest == 3                    # ρίζα -> study -> computing -> φύλλο
