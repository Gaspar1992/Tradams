import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { patchControllerRender } from '../src/utils/controllerRenderHook.ts';

describe('patchControllerRender', () => {
  it('returns null when controller is nullish or has no callable render method', () => {
    assert.equal(patchControllerRender(null), null);
    assert.equal(patchControllerRender(undefined), null);
    assert.equal(patchControllerRender({}), null);
    assert.equal(patchControllerRender({ render: undefined }), null);
  });

  it('forwards this, arguments, and return value, and restores an own render property idempotently', () => {
    const order = [];
    let capturedThis = null;
    let capturedArgs = null;

    const originalRender = function (...args) {
      capturedThis = this;
      capturedArgs = args;
      order.push('render');
      return 'rendered-frame';
    };
    const controller = { render: originalRender };

    const hook = patchControllerRender(controller, {
      onAfterRender: () => order.push('after'),
      onFinally: () => order.push('finally'),
    });

    assert.ok(hook);
    assert.notEqual(controller.render, originalRender);
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), true);

    const result = controller.render(16.67, 'arg2');
    assert.equal(result, 'rendered-frame');
    assert.equal(capturedThis, controller);
    assert.deepEqual(capturedArgs, [16.67, 'arg2']);
    assert.deepEqual(order, ['render', 'after', 'finally']);

    hook.restore();
    assert.equal(controller.render, originalRender);
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), true);

    // Restoring again is a no-op even if controller.render is later reassigned.
    const laterOverride = () => 'override';
    controller.render = laterOverride;
    hook.restore();
    assert.equal(controller.render, laterOverride);
  });

  it('deletes the own wrapper property on restore when render is inherited from a prototype', () => {
    let calls = 0;
    const proto = {
      render(label) {
        calls += 1;
        return `proto:${label}`;
      },
    };
    const controller = Object.create(proto);

    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), false);

    const hook = patchControllerRender(controller);
    assert.ok(hook);
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), true);
    assert.equal(controller.render('frame-1'), 'proto:frame-1');
    assert.equal(calls, 1);

    hook.restore();
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), false);
    assert.equal(controller.render, proto.render);
    assert.equal(controller.render('frame-2'), 'proto:frame-2');
    assert.equal(calls, 2);
  });

  it('preserves an external override if controller.render is replaced before restore()', () => {
    const originalRender = () => 'orig';
    const teardownNoop = () => 'noop';
    const controller = { render: originalRender };

    const hook = patchControllerRender(controller);
    assert.ok(hook);

    controller.render = teardownNoop;
    hook.restore();

    assert.equal(controller.render, teardownNoop);
    assert.equal(controller.render(), 'noop');
  });

  it('skips onAfterRender and still runs onFinally when original render throws', () => {
    const events = [];
    const controller = {
      render() {
        events.push('render-throws');
        throw new Error('render failure');
      },
    };

    const hook = patchControllerRender(controller, {
      onAfterRender: () => events.push('after'),
      onFinally: () => {
        events.push('finally');
        hook?.restore();
      },
    });

    assert.ok(hook);
    assert.throws(() => controller.render(), /render failure/);
    assert.deepEqual(events, ['render-throws', 'finally']);
    assert.equal(controller.render.name, 'render');
  });

  it('keeps queued bound requestAnimationFrame callbacks forwarding after restore without re-running hook callbacks', () => {
    const rafQueue = [];
    let renderCalls = 0;
    let afterCalls = 0;
    let finallyCalls = 0;

    const proto = {
      render() {
        renderCalls += 1;
        rafQueue.push(this.render.bind(this));
      },
    };
    const controller = Object.create(proto);

    const hook = patchControllerRender(controller, {
      onAfterRender: () => {
        afterCalls += 1;
      },
      onFinally: () => {
        finallyCalls += 1;
      },
    });

    assert.ok(hook);
    // Queue a bound reference to the wrapped render before restore().
    controller.render();
    assert.equal(renderCalls, 1);
    assert.equal(afterCalls, 1);
    assert.equal(finallyCalls, 1);
    assert.equal(rafQueue.length, 1);

    hook.restore();
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), false);
    assert.equal(controller.render, proto.render);

    // Executing the stale queued wrapped callback must still forward to proto.render
    // and keep scheduling subsequent frames, without invoking hook callbacks again.
    for (let i = 0; i < 4; i += 1) {
      const cb = rafQueue.shift();
      assert.ok(cb, `Expected queued rAF callback on frame ${i + 1}`);
      cb();
    }

    assert.equal(renderCalls, 5);
    assert.equal(afterCalls, 1);
    assert.equal(finallyCalls, 1);
  });
});
