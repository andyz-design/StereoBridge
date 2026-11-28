import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * Java implementation of the PCM packet splitting used by StereoBridge.
 *
 * This example runs independently of WASAPI; the runnable Windows server is
 * server.py. A Java-only capture server would need a Windows WASAPI loopback
 * binding (JNI/JNA) or an equivalent native bridge.
 *
 * Usage: javac StereoPacket.java && java StereoPacket
 */
public final class StereoPacket {
    private StereoPacket() {}

    /** Interleaved stereo float: L0, R0, L1, R1... */
    public static byte[] splitChannel(
            float[] interleaved, int channel, long firstFrame, double firstMs) {
        if (channel != 0 && channel != 1)
            throw new IllegalArgumentException("channel must be 0 or 1");
        if (interleaved.length % 2 != 0)
            throw new IllegalArgumentException("input must be stereo pairs");
        int frames = interleaved.length / 2;
        ByteBuffer buf = ByteBuffer.allocate(12 + frames * 2).order(ByteOrder.LITTLE_ENDIAN);
        buf.putInt((int) (firstFrame & 0xffffffffL));
        buf.putDouble(firstMs);
        for (int i = channel; i < interleaved.length; i += 2) {
            float v = Math.max(-1.0f, Math.min(1.0f, interleaved[i]));
            buf.putShort((short) (v * 32767));
        }
        return buf.array();
    }

    public static void main(String[] args) {
        float[] stereo = {0.0f, 1.0f, -1.0f, 0.25f, 0.5f, -0.5f};
        byte[] left = splitChannel(stereo, 0, 27, 12345.0);
        byte[] right = splitChannel(stereo, 1, 27, 12345.0);
        System.out.println("Header size: 12 bytes; payload: mono PCM16 little-endian");
        System.out.println("Left packet length: " + left.length + " bytes");
        System.out.println("Right packet length: " + right.length + " bytes");
        System.out.println("Left sample 1: " + ByteBuffer.wrap(left, 12, 2)
                .order(ByteOrder.LITTLE_ENDIAN).getShort());
        System.out.println("Right sample 1: " + ByteBuffer.wrap(right, 12, 2)
                .order(ByteOrder.LITTLE_ENDIAN).getShort());
    }
}
