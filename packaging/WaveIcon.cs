using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

// Draw the same five-bar waveform at each Windows icon resolution.
class WaveIcon {
    static void Main(string[] args) {
        int[] sizes = {16,24,32,48,64,128,256};
        using (var writer = new BinaryWriter(File.Create(args[0]))) {
            writer.Write((ushort)0); writer.Write((ushort)1); writer.Write((ushort)sizes.Length);
            int offset = 6 + sizes.Length * 16;
            foreach (int n in sizes) {
                using (var bmp = new Bitmap(n,n))
                using (var g = Graphics.FromImage(bmp))
                using (var path = new GraphicsPath())
                using (var wave = new LinearGradientBrush(new Rectangle(0,0,100,100),Color.FromArgb(255,209,99),Color.FromArgb(248,116,12),90f))
                using (var pen = new Pen(wave,9))
                using (var buf = new MemoryStream()) {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.ScaleTransform(n/100f,n/100f);
                    path.AddArc(2,2,44,44,180,90); path.AddArc(54,2,44,44,270,90);
                    path.AddArc(54,54,44,44,0,90); path.AddArc(2,54,44,44,90,90); path.CloseFigure();
                    using(var fill = new SolidBrush(Color.FromArgb(25,26,31))) g.FillPath(fill,path);
                    pen.StartCap = pen.EndCap = LineCap.Round;
                    for(int j=-2;j<=2;j++) { int h=26-10*Math.Abs(j); g.DrawLine(pen,50+j*14,50-h,50+j*14,50+h); }
                    bmp.Save(buf,ImageFormat.Png); byte[] png = buf.ToArray();
                    writer.Write((byte)n); writer.Write((byte)n); writer.Write((ushort)0);
                    writer.Write((ushort)1); writer.Write((ushort)32); writer.Write(png.Length); writer.Write(offset);
                    long pos=writer.BaseStream.Position; writer.Seek(offset,SeekOrigin.Begin); writer.Write(png);
                    offset+=png.Length; writer.Seek((int)pos,SeekOrigin.Begin);
                }
            }
        }
    }
}
