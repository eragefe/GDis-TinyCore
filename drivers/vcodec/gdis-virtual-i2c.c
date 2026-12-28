// SPDX-License-Identifier: GPL-2.0
/*
 * GDis virtual I2C adapter for AK4458 development.
 *
 * Registers a virtual I2C adapter from a Device Tree platform device.
 * Emulates an 8-bit register / 8-bit value device at address 0x10.
 */

#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/i2c.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/mutex.h>
#include <linux/slab.h>

#define GDIS_CODEC_ADDR 0x10

struct gdis_virtual_i2c {
	struct i2c_adapter adapter;
	struct mutex lock;
	u8 registers[256];
	u8 reg_pointer;
};

static int gdis_i2c_xfer(struct i2c_adapter *adapter,
			 struct i2c_msg *msgs, int num)
{
	struct gdis_virtual_i2c *priv = i2c_get_adapdata(adapter);
	int i, j;

	if (!priv || num <= 0)
		return -EINVAL;

	mutex_lock(&priv->lock);

	for (i = 0; i < num; i++) {
		struct i2c_msg *msg = &msgs[i];

		if (msg->addr != GDIS_CODEC_ADDR ||
		    (msg->flags & I2C_M_TEN)) {
			mutex_unlock(&priv->lock);
			return -ENXIO;
		}

		if (msg->flags & I2C_M_RD) {
			for (j = 0; j < msg->len; j++)
				msg->buf[j] =
					priv->registers[priv->reg_pointer++];
		} else {
			if (msg->len < 1) {
				mutex_unlock(&priv->lock);
				return -EINVAL;
			}

			priv->reg_pointer = msg->buf[0];

			for (j = 1; j < msg->len; j++)
				priv->registers[priv->reg_pointer++] =
					msg->buf[j];
		}
	}

	mutex_unlock(&priv->lock);

	return num;
}

static u32 gdis_i2c_functionality(struct i2c_adapter *adapter)
{
	return I2C_FUNC_I2C;
}

static const struct i2c_algorithm gdis_i2c_algorithm = {
	.master_xfer = gdis_i2c_xfer,
	.functionality = gdis_i2c_functionality,
};

static int gdis_virtual_i2c_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gdis_virtual_i2c *priv;
	int ret;

	priv = devm_kzalloc(dev, sizeof(*priv), GFP_KERNEL);
	if (!priv)
		return -ENOMEM;

	mutex_init(&priv->lock);

	priv->adapter.owner = THIS_MODULE;
	priv->adapter.algo = &gdis_i2c_algorithm;
	priv->adapter.dev.parent = dev;
	priv->adapter.dev.of_node = dev->of_node;

	strscpy(priv->adapter.name,
		"GDis virtual AK4458 I2C",
		sizeof(priv->adapter.name));

	i2c_set_adapdata(&priv->adapter, priv);

	ret = devm_i2c_add_adapter(dev, &priv->adapter);
	if (ret)
		return dev_err_probe(dev, ret,
				     "Failed to register virtual I2C adapter\n");

	platform_set_drvdata(pdev, priv);

	dev_info(dev, "Registered virtual I2C adapter i2c-%d\n",
		 priv->adapter.nr);

	return 0;
}

static const struct of_device_id gdis_virtual_i2c_of_match[] = {
	{ .compatible = "gdis,virtual-i2c-adapter" },
	{ }
};
MODULE_DEVICE_TABLE(of, gdis_virtual_i2c_of_match);

static struct platform_driver gdis_virtual_i2c_driver = {
	.probe = gdis_virtual_i2c_probe,
	.driver = {
		.name = "gdis-virtual-i2c",
		.of_match_table = gdis_virtual_i2c_of_match,
	},
};

module_platform_driver(gdis_virtual_i2c_driver);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("GDis");
MODULE_DESCRIPTION("GDis virtual I2C adapter for AK4458 development");
