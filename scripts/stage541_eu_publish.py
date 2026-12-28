"""Publish a protected EU generation through the installed release controller."""

import argparse
from dataclasses import replace
import hashlib
from importlib import import_module
from importlib.util import find_spec
import json
from pathlib import Path

if __package__:
    from .report_contact_release_guard import image_protects_report_contacts
else:
    from report_contact_release_guard import image_protects_report_contacts


def _require_protected_image(controller, sha: str, image: str) -> None:
    if not controller.SHA.fullmatch(sha) or not controller.IMAGE_ID.fullmatch(image):
        raise ValueError("Protected release requires an exact SHA and image")
    if not image_protects_report_contacts(image, lambda *args, timeout: controller.execute(
        [*controller.DOCKER, *args[1:]], timeout=timeout,
    )):
        raise RuntimeError("Selected image did not prove Report AI response protection")


def publish_protected(store, generation: int, sha: str, image: str, origin: str, ipv4: str) -> None:
    controller = import_module("scripts.drcloudy_cutover")
    with store.locked():
        state = controller.read_release_or_fence(store)
        state.check_generation(generation)
        if (state.phase != "local_ready" or store.stopped.exists() or store.ingress.exists()
                or state.candidate is not None or not state.current):
            raise RuntimeError("Protected publication requires closed ingress and a local-ready release")
        if state.current.get("sha") != sha or state.current.get("image") != image:
            raise RuntimeError("Current release does not match the approved protected image")
        _require_protected_image(controller, sha, image)
        try:
            controller.publish(store, generation, origin, ipv4)
        except BaseException as failure:
            try:
                try:
                    store.request_stop()
                finally:
                    try:
                        store.close_ingress()
                    finally:
                        controller.stop_release_processes()
                interrupted = controller.read_release_or_fence(store)
                if interrupted.phase != "stopped":
                    store.write(replace(interrupted, phase="stopped"))
            except Exception as cleanup:
                raise failure from cleanup
            raise


def recover_protected(store, generation: int, sha: str, image: str, origin: str) -> None:
    controller = import_module("scripts.drcloudy_cutover")
    with store.locked():
        state = controller.read_release_or_fence(store)
        state.check_generation(generation)
        requests = store.stop_requests()
        if (state.phase not in {"stopped", "blocked"} or not requests or store.ingress.exists()
                or not state.current or state.candidate is not None):
            raise RuntimeError("Protected recovery requires a settled stopped release")
        if controller.running_workers() or controller.migration_workers():
            raise RuntimeError("Protected recovery requires stopped workers and migrations")
        _require_protected_image(controller, sha, image)
        release = controller.LocalRelease(store.root, sha, origin)
        release.verify_model()
        revisions = release.revision()
        if (release.image != image or revisions != state.current.get("revisions")
                or revisions != release.declared_revisions()):
            raise RuntimeError("Protected recovery image or database revisions disagree")
        if state.current.get("sha") == sha:
            if state.current.get("image") != image:
                raise RuntimeError("Protected recovery must keep the approved image for the current SHA")
            controller.restart_approved(store, state, rollback=False, origin=origin, requests=requests)
            return

        candidate = {"sha": sha, "image": image}
        progress = store.write(replace(state, generation=state.generation + 1,
                                       phase="preparing", candidate=candidate))
        try:
            release.initialize_dependencies()
            release.backup()
            store.clear_stop(requests)
            release.start_worker()
            if store.stopped.exists():
                raise RuntimeError("DrCloudy received a new stop request")
            store.write(replace(progress, phase="local_ready", candidate=None,
                                current=dict(candidate, revisions=revisions), previous=state.current))
        except BaseException:
            controller.recover_pre_migration(store, progress)
            raise


def _require_installed_controller(root: Path, pin_path: Path) -> None:
    expected = json.loads(pin_path.read_text())["files"]
    actual = {}
    for module in ("scripts.drcloudy_cutover", "scripts.drcloudy_state", "scripts.drcloudy_release"):
        name = module.replace(".", "/") + ".py"
        source = (root / name).resolve()
        spec = find_spec(module)
        if spec is None or spec.origin is None or Path(spec.origin).resolve() != source:
            raise RuntimeError("Installed release controller import path changed")
        actual[name] = hashlib.sha256(source.read_bytes()).hexdigest()
    if actual != expected:
        raise RuntimeError("Installed release controller identity changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("publish", "recover"))
    parser.add_argument("--generation", type=int, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--ipv4")
    parser.add_argument("--controller-pin", type=Path, required=True)
    args = parser.parse_args()
    if args.operation == "publish" and not args.ipv4:
        parser.error("publish requires --ipv4")
    controller_root = Path("/opt/drcloudy/controller")
    _require_installed_controller(controller_root, args.controller_pin)
    state_module = import_module("scripts.drcloudy_state")
    store = state_module.StateStore(controller_root.parent)
    if args.operation == "recover":
        recover_protected(store, args.generation, args.sha, args.image, args.origin)
    else:
        publish_protected(store, args.generation, args.sha, args.image, args.origin, args.ipv4)


if __name__ == "__main__":
    main()
